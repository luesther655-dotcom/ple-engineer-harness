"""Unit and mock-protocol integration tests for ple-engineer-harness.

Runs locally without Docker or external API keys by:
  1. Validating submission.yaml against google-research/ple's official kit/spec.py (when present).
  2. Testing serve.py helpers (clip, effort clamping, cache breakpoints, compaction).
  3. Testing MCPRegistry direct vs lazy meta-tool switching.
  4. Running a full end-to-end async WebSocket session against a mocked OpenAI SSE
     endpoint and a mocked evaluator verifying handshake, write_file, edit_file,
     read_file, bash, usage reporting, and done.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import unittest
import tempfile
import contextlib
import io
import zipfile
from unittest.mock import AsyncMock, patch
from pathlib import Path
from types import SimpleNamespace

HARNESS_DIR = Path(__file__).resolve().parent.parent
PLE_REPO_DIR = HARNESS_DIR.parent / "ple"
sys.path.insert(0, str(HARNESS_DIR))

os.environ.setdefault("MODEL_NAME", "google-cloud/gemini-4-argon")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:9/v1")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

import serve  # noqa: E402
import taskbridge  # noqa: E402
import sources


class FakeChunk:
    def __init__(self, content=None, tool_calls=None, finish_reason=None, usage=None):
        self.usage = usage
        if content is None and tool_calls is None and finish_reason is None:
            self.choices = []
        else:
            delta = SimpleNamespace(content=content, tool_calls=tool_calls)
            self.choices = [SimpleNamespace(delta=delta, finish_reason=finish_reason)]


class FakeToolCallDelta:
    def __init__(self, index, tc_id=None, name=None, arguments=None, extra=None):
        self.index = index
        self.id = tc_id
        self.function = SimpleNamespace(name=name, arguments=arguments)
        self._extra = extra or {}

    def model_dump(self, exclude_none=True):
        out = {"index": self.index, "id": self.id, "type": "function"}
        out.update(self._extra)
        return out


class FakeStream:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._chunks:
            raise StopAsyncIteration
        return self._chunks.pop(0)


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("Unexpected extra model call")
        return FakeStream(self.responses.pop(0))


class FakeClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses))


class FakeSession:
    def __init__(self, mcp_servers=None, time_left_sec=1800):
        self.instruction = "Compute 2+2 and write /app/result.txt."
        self.workdir = "/app"
        self.limits = {"agent_timeout_sec": time_left_sec}
        self.mcp_servers = mcp_servers or []
        self.final_message = ""
        self.files: dict[str, bytes] = {}
        self.logs: list[str] = []
        self.usages: list[tuple] = []
        self._left = time_left_sec

    def time_left(self):
        return self._left

    async def log(self, text):
        self.logs.append(text)

    async def usage(self, model, inp, out, cache=0):
        self.usages.append((model, inp, out, cache))

    async def exec(self, command, timeout_sec=120):
        return {"exit_code": 0, "output": f"ran: {command}", "truncated": False, "timed_out": False}

    async def read_file(self, path):
        if path not in self.files:
            raise taskbridge.TaskError(f"missing: {path}")
        return self.files[path]

    async def write_file(self, path, data, append=False):
        b = data.encode("utf-8") if isinstance(data, str) else data
        if append and path in self.files:
            self.files[path] += b
        else:
            self.files[path] = b
        return len(self.files[path])

    async def http(self, url, method="POST", headers=None, body=None, timeout_sec=120):
        return {"status": 200, "headers": {}, "body": b"{}", "truncated": False}


class TestSubmissionSpec(unittest.TestCase):
    def test_submission_yaml_valid(self):
        spec_path = HARNESS_DIR / "submission.yaml"
        self.assertTrue(spec_path.exists())
        text = spec_path.read_text(encoding="utf-8")
        # Ensure LF line endings and no API key leakage
        self.assertNotIn("\r\n", text)
        self.assertIn("name: ple-engineer-harness", text)
        self.assertIn("model_api: google-cloud/", text)
        self.assertIn("serve:", text)

        if PLE_REPO_DIR.exists():
            sys.path.insert(0, str(PLE_REPO_DIR))
            try:
                from kit import spec  # type: ignore

                loaded = spec.load(HARNESS_DIR)
                self.assertEqual(loaded.name, "ple-engineer-harness")
                self.assertTrue(loaded.model.api.startswith("google-cloud/"))
            except ImportError:
                pass  # PyYAML or optional kit dep missing in local Python

    def test_serve_has_lf_line_endings(self):
        raw = (HARNESS_DIR / "serve.py").read_bytes()
        self.assertNotIn(b"\r\n", raw)

    def test_no_task_hardcoding_or_env_keys(self):
        src = (HARNESS_DIR / "serve.py").read_text(encoding="utf-8")
        for forbidden in ("AIza", "sk-ant-", "sk-proj-", "data-center-site-model", "fire-test-validation"):
            self.assertNotIn(forbidden, src)


class TestHelpers(unittest.TestCase):
    def test_evidence_quotes_match_their_own_sources(self):
        packet = {"001": "The clearance must be at least 50 mm.", "002": "Different document"}
        row = "1|Design guide|1.2|Minimum clearance|50|mm|all|clearance must be at least 50 mm"
        values = serve.grounded_rows(packet, "\n".join([row, row, "002" + row[1:], "malformed"]))
        self.assertEqual(len(values), 1)
        self.assertTrue(values[0].startswith("001\t"))

    def test_quote_from_addressed_line(self):
        packet = {"012": "spec\n19: The minimum span shall be six metres."}
        row = "012|Design guide|1.2|Minimum span|6|m|all|19"
        values = serve.grounded_rows(packet, row + "\n" + row.replace("19", "91"))
        self.assertEqual(len(values), 1)
        self.assertIn("six metres", values[0])
        packet["012"]+="\n20: All spans.\n22: Exceptions"
        valid=row.replace("19","[Lines 19-20]").replace("|","\t")
        self.assertIn("All spans.",serve.grounded_rows(packet,valid)[0])
        self.assertFalse(serve.grounded_rows(packet,valid.replace("19-20","19-22")))

    def test_explicit_destinations(self):
        self.assertEqual(serve.target_file("Write your deliverable to `/filesystem/job A/result.zip`.", "/"),
                         "/filesystem/job A/result.zip")
        self.assertEqual(serve.target_file("memo saved as Project Files/out.docx.", "/filesystem"),
                         "/filesystem/Project Files/out.docx")
        for request in ("Read design.pdf.", "Saved as ../a.zip", "Produce an answer"):
            self.assertIsNone(serve.target_file(request, "/filesystem"))

    def test_trace_window(self):
        script = "\n".join(f"line {n}" for n in range(1,31))
        window = serve.trace_window(script,'File "/tmp/x/build.py", line 18, in make')
        self.assertIn("18  line 18",window)
        self.assertNotIn("line 1\n",window)
        self.assertEqual(serve.trace_window(script,'File "lib.py", line 20'),"")

    def test_script_fence(self):
        self.assertEqual(serve.extract_script("print(3)\n}"), "print(3)")
        self.assertEqual(serve.extract_script("a={1: 2}"), "a={1: 2}")
        self.assertEqual(serve.extract_script("```python\nprint(2)\n```}"), "print(2)")
        self.assertEqual(serve.extract_script("print(3)\n```}"), "print(3)")
        self.assertEqual(serve.extract_script("Here\n```python\nprint(1)\n```\n"), "print(1)")
        script = 's = """\n```json\n{}\n```\n"""\nprint(s)'
        self.assertEqual(serve.extract_script("```python\n" + script + "\n```"), script)

    def test_membrane_linear_superposition(self):
        try:
            import numpy as np
            import scipy
        except ImportError:
            self.skipTest("scipy required")
        ns={}
        exec(sources.OUTPUT_HELPERS,ns)
        nodes,cells=ns["mesh"]([(0,0),(5,0),(5,5),(0,5)],[[(1,1),(4,1),(4,4),(1,4)]],1)
        self.assertEqual(cells.shape,(16,4))
        self.assertEqual(nodes.shape,(32,2))
        self.assertEqual(set(cells.ravel()),set(range(len(nodes))))
        xy=[(0,0),(2,0),(2,1),(0,1)]
        loads=np.zeros((4,2,2))
        loads[2:,1,:]=[4,-8]
        supports=[(0,0,5),(0,1,8),(1,1,8)]
        u,q,b,r=ns["membrane"](xy,[(0,1,2,3)],(30,20,10),[(0,3,10),(1,2,10)],supports,loads)
        np.testing.assert_allclose(u[2:,1,0],.5+4/30)
        np.testing.assert_allclose(r[1:,0],4)
        np.testing.assert_allclose(b[:,0],4/3)
        np.testing.assert_allclose(q,0,atol=1e-10)
        np.testing.assert_allclose(u[:,:,1],-2*u[:,:,0])
        with self.assertRaises(ValueError):
            ns["membrane"](xy,[(0,3,2,1)],(3,2,1),[],supports,loads)

    def test_verify_ledger(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"review.docx"
            with zipfile.ZipFile(f,"w") as z:
                z.writestr("word/document.xml", "<doc><tr><tc><t>5.40</t></tc></tr></doc>")
            (Path(d)/"items.txt").write_text("LIMITED PRICING SCOPE: 7.\nCLASS CONFLICT 5.40@061\nPOTENTIAL LINEAR WORK 5.43@061\n")
            check=subprocess.run([sys.executable,"-c",serve.PROBE+serve.DETAIL,str(f),d],
                                 capture_output=True,text=True,check=True)
            self.assertIn("omitted candidate codes ['5.43']",check.stdout)
            self.assertIn("Current line: 5.40",check.stdout)
            self.assertIn("Code outside scope",check.stdout)
            samples=[(2,"base.pdf","061",["7.21 Gravel LF $50.00"])]
            self.assertIn("LIMITED PRICING SCOPE: 7.",sources.crosswalk(samples,"Limit to Section 7"))
            self.assertNotIn("LIMITED PRICING",sources.crosswalk(samples,"Refer to Section 7"))

    def test_register_gap(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"matrix.csv"
            f.write_text("document,clause,requirement\nABC-32,1.2,density\n")
            (Path(d)/"facts.tsv").write_text("document\tclause\nABC-32\t1.2\nABC-32\t1.3\n")
            result=subprocess.run([sys.executable,"-c",serve.PROBE+serve.DETAIL,str(f),d],
                                  capture_output=True,text=True,check=True)
            self.assertIn("ABC-32 1.3",result.stdout)
            self.assertNotIn("ABC-32 1.2",result.stdout)

    def test_archive_check(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "test.zip"
            args = [sys.executable, "-c", serve.PROBE, str(file)]
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
            with zipfile.ZipFile(file, "w") as z:
                z.writestr("report.txt", "abc")
                z.writestr("table.csv", "a,b\n12,13\n14\n")
                z.writestr("plan.dxf", "A MODEL UNIT-410-A\nB MODEL UNIT-340-A\n")
            (Path(tmp) / "codes.json").write_text(json.dumps({
                "UNIT": {"UNIT-340-A": ["013", True], "UNIT-440-A": ["022", True]}}))
            verify = subprocess.run([sys.executable, "-c", serve.PROBE + serve.CODE_CHECK, str(file),
                                     tmp, sources.CODE_PATTERN], capture_output=True, text=True, check=True)
            self.assertIn("Not found in active extracts: UNIT-410-A", verify.stdout)
            self.assertNotIn("Not found in active extracts: UNIT-340-A", verify.stdout)
            self.assertIn("UNIT-440-A @022", verify.stdout)
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 0)
            checked = subprocess.run([sys.executable, "-c", serve.PROBE + serve.DETAIL, str(file)],
                                     capture_output=True, text=True, check=True)
            self.assertIn("inconsistent width 1", checked.stdout)
            file.write_bytes(b"invalid")
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)

    def test_index_scope(self):
        self.assertEqual(serve.project_root("Working in `/filesystem/Project A`", "/"), "/filesystem/Project A")
        for invalid in ["/", "/filesystem/../tests", "/other", "."]:
            self.assertIsNone(serve.project_root("Brief", invalid))

    def test_text_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "task.md").write_text("read first")
            (root / "tests").mkdir()
            (root / "tests" / "ignore.txt").write_text("ignore")
            with zipfile.ZipFile(root / "memo.docx", "w") as doc:
                doc.writestr("word/document.xml", '<root><p><t>item</t><t> 12</t></p></root>')
            with patch("sources.tempfile.mkdtemp", return_value=tmp + "/.scratch"):
                (root / ".scratch").mkdir()
                with contextlib.redirect_stdout(io.StringIO()):
                    sources.index(root)
            self.assertNotIn("ignore", (root / ".scratch/index.csv").read_text())
            self.assertIn("item 12", (root / ".scratch/001.txt").read_text())

    def test_export_helpers(self):
        import importlib.util
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = {"__file__":str(root/"designio.py")}
            exec(sources.OUTPUT_HELPERS, module)
            (root/"facts.tsv").write_text("source\tvalue\n1\t5\n")
            self.assertEqual(module["facts"]()[0]["value"], "5")
            (root/"facts.tsv").write_text("source\tdocument\tclause\trequirement\tvalue\tunits\tscope\n"+
                "001\tAB-01\t2.1\tSpan\t10\tm\t-\n"*2,encoding="utf8")
            fields=["id","document","clause","value","items_bound"]
            self.assertEqual(module["requirements"](fields,scope="East"),
                             [["REQ-001","AB-01","2.1","10 m","East"]])
            self.assertEqual(module["requirements"](fields,exclude=["001"]),[])
            if importlib.util.find_spec("docx") and importlib.util.find_spec("openpyxl"):
                from docx import Document
                from openpyxl import load_workbook
                rows = [["id","sum"],["abc",5]]
                module["memo"](root/"note.docx", "Review", ["# Changes",rows])
                self.assertEqual(Document(root/"note.docx").tables[0].cell(1,1).text,"5")
                module["workbook"](root/"data.xlsx", {"Data":rows})
                book = load_workbook(root/"data.xlsx")
                self.assertEqual(book["Data"]["B2"].value,5)
                book.close()
            dest=root/"files.zip"
            module["package"](dest,{"data.tsv":root/"facts.tsv"})
            saved=dest.read_bytes()
            with self.assertRaises(ValueError):
                module["package"](dest,{"data.tsv":root/"missing.tsv"})
            self.assertEqual(dest.read_bytes(),saved)

    def test_original_subtotals(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl required")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            wb=openpyxl.Workbook()
            wb.active.append(["A",13])
            wb.active.append(["B",21.5])
            wb.active.append(["Subtotal","=SUM(B1:B2)"])
            file=root/"Initial costs.xlsx"
            wb.save(file)
            wb.close()
            docs=[(1,file.name,"001",list(sources.lines(file)))]
            self.assertIn("BASE B3 = 34.5000","\n".join(sources.original_totals(root,docs,"See Initial costs")))
            self.assertFalse(list(sources.original_totals(root,docs,"other book")))

    def test_numeric_worksheet_recalculation(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl not installed")
        module = {}
        exec(sources.OUTPUT_HELPERS,module)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"budget.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append([1, 3.125, "=ROUND(A1*$B$1,2)"])
            ws.append([2, 5, "=A2*B2"])
            ws["C3"]="=SUM(C1:C2)"
            ws["C4"]="=CEILING(C3,10)"
            ws["C5"]="=C5"
            ws["C6"]="=DANGEROUS(C1)"
            wb.save(path)
            recalc=module["recalc"]
            self.assertEqual(recalc(path,ws.title,["C3","C4"]),{"C3":13.13,"C4":20})
            self.assertEqual(recalc(path,ws.title,["C4"],{"A2":5}),{"C4":30})
            for key in ("C5","C6"):
                with self.assertRaises(ValueError):
                    recalc(path,ws.title,[key])

    def test_missing_data_in_populated_workbook(self):
        import subprocess
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl not installed")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"design.xlsx"
            dest=path.with_suffix(".zip")
            b=openpyxl.Workbook()
            b.active.title="Details"
            b.active.append(["ID","value"])
            s=b.create_sheet("Inputs")
            s.append(["source"])
            s.append([0])
            b.save(path)
            with zipfile.ZipFile(dest,"w") as z:
                z.write(path,path.name)
            result=subprocess.run([sys.executable,"-c",serve.PROBE,str(dest)],
                                  capture_output=True,check=True,text=True)
            self.assertIn("HEADER-ONLY SHEET: design.xlsx Details",result.stdout)
            self.assertNotIn("Inputs",result.stdout)

    def test_local_profile_and_void(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"test.ifc"
            file.write_text("""#1=IFCCARTESIANPOINT((1.,2.));
#2=IFCPOLYLINE((#1,#1));
#3=IFCPRODUCTDEFINITIONSHAPE($,$,(#2));
#4=IFCWALL('guid',$,'Wall test',$,$,$,#3);
#5=IFCOPENINGELEMENT('ref',$,'Window',$,$,$,#3);
#6=IFCRELVOIDSELEMENT('ref',$,$,$,#4,#5);
#7=IFCPROPERTYSINGLEVALUE('Width',$,IFCREAL(35.),$);
#8=IFCPROPERTYSET('ref',$,$,$,(#7));
#9=IFCRELDEFINESBYPROPERTIES('ref',$,$,$,(#4),#8);""")
            records=[]
            output = list(sources.ifc_rows(file,records))
            self.assertEqual(records[0]["props"]["Width"],35)
            self.assertEqual(records[1]["parent"],records[0]["id"])
            self.assertEqual(records[0]["loops"][0][0],[1.,2.])
            module={}
            exec(sources.OUTPUT_HELPERS,module)
            self.assertEqual(module["intervals"](0,12,[(-1,2),(9,5),(7,10)]),[(2,5),(10,12)])
            self.assertIn("Width=35.", output[1])
            self.assertIn("voids #4", output[2])
            self.assertIn("poly=(1.,2.)", output[1])

    def test_point_bands(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"survey.ply"
            file.write_text("ply\nformat ascii 1.0\nelement vertex 2\nproperty float x\n"
                            "property float y\nproperty float z\nend_header\n1 2 3.01\n2 3 3.02\n")
            output = list(sources.lines(file))
            self.assertIn("count 2", output[-1])
            self.assertIn("(3.01, 3.02)", output[-1])

    def test_cross_document_rows(self):
        tags=list(sources.tagged_rows(["Tag   Station Rim Elev Invert In Invert Out",
             "Z-21     inlet +  7+01.00   124.44  117.30  116.24","         junction",
             "         box","Quantity survey"]))
        self.assertIn("inlet + junction box",tags[0])
        self.assertIn("8.20",tags[0])
        self.assertNotIn("Quantity survey",tags[0])
        extra=["L5 Z-23 junction box (type B) 7+20.00 | rim minus lowest invert = 9.50"]
        combined=list(sources.schedule_groups(tags+extra+extra))
        self.assertEqual(len(combined),1)
        self.assertIn("junction box | distinct tags 2",combined[0])
        source=[(2,"doc.xlsx","001",["1 A1=3.02 | B1=Example material","2 A2=3.03 | B2=Other item"]),
                (3,"list.pdf","002",["3.02 Example material /t 40","4.07 excluded section"])]
        text=sources.crosswalk(source,"Reconcile Section 3 against the schedule")
        self.assertEqual(text.count("3.02"),2)
        self.assertNotIn("4.07",text)
        self.assertEqual(sources.crosswalk(source,"Check materials"),"")

    def test_trade_family_dedup_and_diameter(self):
        groups={"steel vessel":{"A":"13","B":"8"},"special vessel":{"C":"15","A":"13"}}
        rates=[("1.21","Vessel 24-inch dia depth up to 10 ft EA $350"),
               ("1.22","Vessel 12-inch dia depth up to 8 ft"),
               ("1.23","Vessel additional depth $15")]
        got=" ".join(sources.trade_families(groups,rates,["All vessels are 2-foot inside diameter."]))
        self.assertIn("3 unique tags",got)
        self.assertIn("8 ft across 2",got)
        self.assertIn("120",got)
        self.assertIn("3 EA x 350 = 1050",got)
        self.assertIn("incompatible sizes (1.22)",got)
        self.assertNotIn("base 1.22",got)
        self.assertFalse(list(sources.trade_families(groups,[],[])))

    def test_bind_clauses(self):
        rows=["004\tABC-27 Rev 2\t4.1\tlength\t7\tm\tbeams\t5: p5 The length shall be seven metres.",
              "004\tABC-27\tTable 5\tspan\t7\tm\tbeams\t4: p4 spans"]
        articles=[dict(source="004",document="ABC-27",clause="4.10",line=4,
                       text="Lengths The length shall be seven metres."),
                  dict(source="004",document="ABC-27",clause="4.11",line=6,
                       text="All joints must be tested."),
                  dict(source="005",document="ABC-44",clause="2",line=8,
                       text="These shall be red.")]
        result=serve.bind_clauses(rows,articles)
        self.assertEqual(len(result),3)
        self.assertIn("\t4.10\t",result[0])
        self.assertEqual(result[1],rows[1])
        self.assertIn("tested.",result[2])

    def test_reconciliation_sources(self):
        src=("Takeoff\nEXTRACT 031 Record.pdf\nold\nEXTRACT 048 Docs\\Pipe_Layout.pdf\n"
             "drawing\nEXTRACT 032 Unit Price Book.pdf\nrate\n")
        self.assertEqual(serve.reconciliation_sources(src,"Other"),src)
        result=serve.reconciliation_sources(src,"Reconcile Pipe Layout against rates")
        self.assertNotIn("old",result)
        for s in ("Takeoff","drawing","rate"):
            self.assertIn(s,result)

    def test_clause_identifiers(self):
        lines=["p1 AX-42 Site observations","p2 3. General",
               "p3 3.1 Field testing","p4 Verify all exterior bonds during inspection.",
               "p5 3.10 Retest at scheduled intervals each month."]
        rows=list(sources.clause_index("design.docx",lines))
        self.assertEqual([r[:3] for r in rows],[("AX-42","3.1",3),("AX-42","3.10",5)])
        self.assertNotIn("Retest",rows[0][-1])
        self.assertFalse(list(sources.clause_index("table.xlsx",lines)))
        self.assertFalse(list(sources.clause_index("unlabeled.pdf",lines[1:])))
        rows=list(sources.clause_index("rule.pdf",["--- page 1 ---","Section 31 55 00",*lines[1:]]))
        self.assertEqual(rows[0][0],"Section 31 55 00")

    def test_join_catalogs(self):
        lines=list(sources.catalog_links([(0,"vendor A.pdf","007",["ABC-22-X 12 78 97","ABC-25-Y 12 38 90"]),
                         (1,"price.csv","008",["ABC-22-X,25,50,9","ABC-25-X,95,86,11"])]))
        self.assertEqual(len(lines),1)
        self.assertIn("ABC-22-X",lines[0])
        self.assertIn("007",lines[0])
        self.assertIn("008",lines[0])

    def test_tabular_layout(self):
        rows=['"# Sample book, 2024"', "Price list", "name,cost", '"Steel, brushed",10']
        self.assertEqual(list(sources.data_layout("a.csv",rows)),["Skip 2 leading records. Headers: name,cost"])
        module={}
        exec(sources.OUTPUT_HELPERS,module)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"table.csv"
            f.write_text("\n".join(rows),encoding="utf-8-sig")
            self.assertEqual(module["records"](f),[{"name":"Steel, brushed","cost":"10"}])
        result=list(sources.data_layout("input.xlsx",["--- sheet Incoming ---","1 A1=Header",
            "2 A2=Load | B2=Length | C2=Area","3 A3=abc | B3=2 | C3=3","--- sheet Empty ---"]))
        self.assertEqual(result[0],"--- sheet Incoming --- A2=Load | B2=Length | C2=Area")
        self.assertIn("Empty",result[1])
        self.assertEqual(list(sources.data_layout("items.csv",["name,value","x,1"])),["Headers: name,value"])

    def test_grade_and_endpoints(self):
        lines=["• 12″ PVC pipe invert 25.15′", " downstream invert 24.90′",
               "• 12″ PVC pipe grade: 2%", "• 18″ PVC grade 4%"]
        rates=[("7.01","12-inch PVC LF $52.50")]
        result=list(sources.gradient_runs(lines,rates))
        self.assertEqual(len(result),1)
        self.assertIn("13 LF x 52.50 = 682.50",result[0])
        self.assertFalse(list(sources.gradient_runs(lines[:2],rates)))
        self.assertFalse(list(sources.gradient_runs(lines,[])))

    def test_class_conflict(self):
        cat={"bolted flange":{"A":"1"}}
        data=["All flanges are grade B"]
        self.assertIn("CLASS CONFLICT"," ".join(sources.trade_families(cat,[("1","Grade A flange")],data)))
        self.assertNotIn("CLASS CONFLICT"," ".join(sources.trade_families(cat,[("1","Grade B flange")],data)))

    def test_detail_material_stack(self):
        notes=["Detail — Service road","Surface: Gravel","Width 4m","Detail — Wood post"]
        got=list(sources.detail_specs(notes,[("1.1","Service road with concrete surface")]))
        self.assertEqual(len(got),1)
        self.assertIn("1.1",got[0])
        self.assertIn("Gravel",got[0])

    def test_per_item_marginal_rate(self):
        rows=[("7.01","steel column height up to 15 m"),("7.02","column per additional m $20.00"),
              ("7.03","wall height up to 10 m")]
        groups=list(sources.marginal_costs("Steel column",{"a":"10","b":"17","c":"19.5"},rows))
        self.assertEqual(len(groups),1)
        self.assertIn("6.5 m across 2 tags",groups[0])
        self.assertIn("130",groups[0])

    def test_named_primary_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertTrue(sources.named_document("plans/Site_9B-west.xlsx","See Site 9B West"))
            self.assertFalse(sources.named_document("field.pdf","Review field notes"))
            sources.focus(root, [(8, "criteria.pdf","001",["context"]),
                                 (2, "book/Site_9B-west.xlsx","002",["critical row"])],
                          "See Site 9B West")
            selected = (root / "focus.txt").read_text()
            self.assertTrue(selected.startswith("EXTRACT 002"))
            self.assertIn("critical row", selected)

    def test_phase_priorities(self):
        self.assertIn("exporter", serve.milestone("WORKER", serve.BUILD_AFTER, 22))
        self.assertNotIn("exporter", serve.milestone("VERIFIER", 6, 10))

    def test_clip_middle_truncation(self):
        text = "HEAD_" + ("x" * 500) + "_TAIL"
        clipped = serve.clip(text, limit=100)
        self.assertTrue(clipped.startswith("HEAD_"))
        self.assertTrue(clipped.endswith("_TAIL"))
        self.assertIn("omitted", clipped)

    def test_clamp_effort_gemini(self):
        orig = serve.SUPPORTS_MAX
        try:
            serve.SUPPORTS_MAX = False
            self.assertEqual(serve.clamp_effort("max"), "high")
            self.assertEqual(serve.clamp_effort("medium"), "medium")
            serve.SUPPORTS_MAX = True
            self.assertEqual(serve.clamp_effort("max"), "max")
        finally:
            serve.SUPPORTS_MAX = orig

    def test_cache_breakpoints_claude_only(self):
        msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
        orig = serve.IS_CLAUDE
        try:
            serve.IS_CLAUDE = False
            self.assertIsInstance(serve.mark_cache_breakpoints(msgs)[0]["content"], str)
            serve.IS_CLAUDE = True
            marked = serve.mark_cache_breakpoints(msgs)
            self.assertEqual(marked[0]["content"][0]["cache_control"], {"type": "ephemeral"})
            self.assertEqual(marked[1]["content"][0]["cache_control"], {"type": "ephemeral"})
        finally:
            serve.IS_CLAUDE = orig

    def test_prune_old_tool_outputs(self):
        msgs = [{"role": "system", "content": "sys"}]
        for i in range(6):
            msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "a" * 2000})
        saved = serve.prune_old_tool_outputs(msgs, keep_recent=2, keep_chars=200)
        self.assertGreater(saved, 5000)
        self.assertLess(len(msgs[1]["content"]), 400)
        self.assertEqual(len(msgs[-1]["content"]), 2000)

    def test_rate_limit_detection_and_backoff(self):
        self.assertTrue(serve.is_rate_limit_error(RuntimeError("Error code: 429 RESOURCE_EXHAUSTED")))
        self.assertTrue(serve.is_rate_limit_error(RuntimeError("Rate limit exceeded")))
        self.assertFalse(serve.is_rate_limit_error(RuntimeError("connection reset by peer")))
        w0 = serve.compute_retry_wait(0, rate_limited=True, jitter=False)
        w3 = serve.compute_retry_wait(3, rate_limited=True, jitter=False)
        w20 = serve.compute_retry_wait(20, rate_limited=True, jitter=False)
        self.assertEqual(w0, 10.0)
        self.assertGreater(w3, w0)
        self.assertEqual(w20, serve.RATE_LIMIT_MAX_SEC)

    def test_enforce_max_request_bytes_drops_paired_turns(self):
        msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]
        for i in range(12):
            msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]})
            msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "X" * 8000})
        changed = serve.enforce_max_request_bytes(msgs, None, max_bytes=20000)
        self.assertTrue(changed)
        self.assertLessEqual(serve._payload_bytes(msgs, None), 20000)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1]["role"], "user")
        # Ensure no orphaned tool message directly after user
        if len(msgs) > 2:
            self.assertNotEqual(msgs[2]["role"], "tool")


class TestEndToEndFlow(unittest.IsolatedAsyncioTestCase):
    async def test_review_uses_probe_and_builder_path(self):
        s = FakeSession()
        s.workdir = "/filesystem"
        s.instruction = "Deliverable to `/filesystem/job/output.zip`"
        stages = []
        async def phase(*args, **kw):
            phase_name = kw.get("phase_name") or args[3]
            stages.append(phase_name)
            if phase_name == "WORKER":
                kw["journal"].append("/tmp/report/build.py")
            if phase_name == "REVIEW":
                self.assertIn("/tmp/report/build.py", args[5])
                self.assertIn("test probe", args[5])
            return phase_name
        with patch.object(serve, "create_client", return_value=None), \
             patch.object(serve, "prepare_sources", return_value=""), \
             patch.object(serve, "inspect_target", return_value=(True, "test probe")), \
             patch.object(serve, "run_phase", side_effect=phase):
            self.assertEqual(await serve.solve(s), "REVIEW")
        self.assertEqual(stages, ["PLANNER", "WORKER", "REVIEW"])

    async def test_consistent_workspace(self):
        s = FakeSession()
        s.instruction = "Working in `/filesystem/Job A`."
        s.workdir = "/filesystem"
        result = await serve.execute_tool(s, None, "bash", '{"command":"pwd"}')
        self.assertIn("cd -- '/filesystem/Job A'", result)
        self.assertEqual(serve.local_path(s, "a.txt"), "/filesystem/Job A/a.txt")
        self.assertEqual(serve.local_path(s, "/tmp/a.txt"), "/tmp/a.txt")
    async def test_persistent_evidence(self):
        session = FakeSession()
        session.files["/tmp/evidence-test/packet.json"] = b'{"007":"The minimum air gap is 10 mm."}'
        with patch.object(serve, "call_model", new_callable=AsyncMock) as model:
            model.return_value = {"content": "007|Design guide|A|Gap|10|mm|part|minimum air gap is 10 mm"}
            info = await serve.evidence_table(None, session, "Scratch text extracts in /tmp/evidence-test and source mapping")
        self.assertIn("1 rows", info)
        self.assertIn(b"\t10\tmm", session.files["/tmp/evidence-test/facts.tsv"])

    async def test_parallel_delivery_requires_readable_package(self):
        import asyncio
        session = FakeSession()
        session.workdir = "/filesystem"
        session.instruction = "Deliverable to /filesystem/result.zip"
        tool = {"role":"assistant","content":"","tool_calls":[
            {"id":"r","function":{"name":"bash","arguments":'{"command":"ls"}'}}]}
        async def checkpoint(client,session,messages,target,effort,journal):
            self.assertIn("computed", messages[-1]["content"])
            self.assertIn("ledger", messages[-1]["content"])
            journal.append("/tmp/work/build.py")
            return False
        pending=asyncio.gather(asyncio.sleep(0,result="computed"),asyncio.sleep(0,result="ledger"))
        with patch.object(serve,"call_model",return_value=tool) as model, \
             patch.object(serve,"build_checkpoint",side_effect=checkpoint), \
             patch.object(serve,"inspect_target",side_effect=[(False,"missing"),(True,"HEADER-ONLY SHEET: data"),
                                                               (True,"ok")]) as probe:
            result=await serve.run_phase(None,session,serve.MCPRegistry(session),"WORKER",
                "system","task",serve.WORKER_TOOLS,"low",0,journal=[],pending_plan=pending)
        self.assertIn("independent validation",result)
        self.assertEqual(model.await_count,serve.BUILD_AFTER+3)
        self.assertEqual(probe.await_count,3)

    async def test_final_review_reopens_output(self):
        session=FakeSession()
        session.instruction="Deliverable to /filesystem/summary.zip"
        tool={"role":"assistant","content":"","tool_calls":[
            {"id":"r","function":{"name":"bash","arguments":'{"command":"ls"}'}}]}
        with patch.object(serve,"call_model",return_value=tool) as model, \
             patch.object(serve,"inspect_target",return_value=(True,"valid")) as probe:
            reply=await serve.run_phase(None,session,serve.MCPRegistry(session),"REVIEW",
                "system","task",serve.WORKER_TOOLS,"low",0)
        self.assertIn("reopened",reply)
        self.assertEqual(model.await_count,serve.PHASE_TURNS["REVIEW"])
        self.assertTrue(probe.await_args.kwargs["detailed"])

    async def test_parallel_independent_source_review(self):
        import asyncio
        session=FakeSession()
        note="Scratch text extracts in /tmp/evidence-x and mapping"
        session.files["/tmp/evidence-x/focus.txt"]=b"Allowance from table"
        ready=asyncio.gather(asyncio.sleep(0,result="quantity"),asyncio.sleep(0,result="rate"))
        with patch.object(serve,"call_model",new_callable=AsyncMock) as model:
            model.return_value={"content":"Verify unit conversion"}
            review=await serve.review_during_build(None,session,note,ready)
            self.assertIn("unit conversion",review)
            message=model.await_args.args[2][1]["content"]
            self.assertIn("Allowance from table",message)
            self.assertIn("quantity",message)
            model.side_effect=[{"content":""},{"content":"Check total"}]
            self.assertIn("Check total",await serve.review_during_build(None,session,note,ready))
            model.side_effect=TimeoutError()
            self.assertEqual(await serve.review_during_build(None,session,note,ready),"")
            self.assertEqual(await ready,["quantity","rate"])

    async def test_numerical_plan_fallback_and_context(self):
        session = FakeSession()
        note = "Scratch text extracts in /tmp/evidence-test and mapping"
        with patch.object(serve, "call_model", new_callable=AsyncMock) as model:
            self.assertEqual(await serve.numerical_plan(None, session, note), "")
            model.assert_not_awaited()
            session.files["/tmp/evidence-test/focus.txt"] = b"Two runs at 8 m"
            model.return_value = {"content":"2 x 8 = 16 m"}
            self.assertIn("16 m",await serve.numerical_plan(None, session, note))
            self.assertIn("Two runs",model.await_args.args[2][1]["content"])
            model.side_effect = TimeoutError()
            self.assertEqual(await serve.numerical_plan(None,session,note),"")

    async def test_primary_excerpts_build_only(self):
        session = FakeSession()
        session.files["/tmp/evidence-test/focus.txt"] = b"Document 42. Capacity 500"
        messages = [{"role": "system","content":"Scratch text extracts in /tmp/evidence-test and mapping"}]
        session.exec = AsyncMock(side_effect=[
            dict(exit_code=1, output="missing"), dict(exit_code=0, output="built"),
            dict(exit_code=0, output="verified")])
        with patch.object(serve, "call_model", new_callable=AsyncMock) as model:
            model.return_value = {"role":"assistant","content":"print(42)"}
            await serve.build_checkpoint(None, session, messages, "/filesystem/out.zip","low")
        self.assertIn("Capacity 500",model.await_args.args[2][-1]["content"])
        self.assertNotIn("Capacity 500",str(messages))

    async def test_checkpoint_feedback(self):
        session = FakeSession()
        session.exec = AsyncMock(side_effect=[
            dict(exit_code=1, output="missing"), dict(exit_code=1, output="NameError: unknown"),
            dict(exit_code=1, output="missing")])
        messages = []
        with patch.object(serve, "call_model", new_callable=AsyncMock) as model:
            model.return_value = {"role": "assistant", "content": "```python\nprint(unknown)\n```"}
            await serve.build_checkpoint(None, session, messages, "/filesystem/output.zip", "low")
        self.assertIn("NameError", messages[-1]["content"])
        self.assertIn("FAILED", messages[-1]["content"])

    async def test_checkpoint_preserves_present_file(self):
        session = FakeSession()
        session.exec = AsyncMock(return_value=dict(exit_code=0, output="ok"))
        messages = []
        await serve.build_checkpoint(None, session, messages, "/filesystem/output.zip", "low")
        self.assertEqual(session.exec.await_count, 1)
        self.assertIn("ok", messages[-1]["content"])

    async def test_full_plan_work_verify_pass_with_thought_signature(self):
        usage = SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=40,
            prompt_tokens_details=SimpleNamespace(cached_tokens=20),
        )
        # 1. Planner calls bash, then emits contract
        # 2. Worker writes /app/result.txt, then edits it, then summarizes
        # 3. Verifier reads /app/result.txt, then emits PASS
        responses = [
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(
                            0,
                            "tc1",
                            "bash",
                            '{"command": "ls -la"}',
                            extra={"extra_content": {"google": {"thought_signature": "sig123"}}},
                        )
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="Contract: write /app/result.txt with value 4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc2", "write_file", json.dumps({"path": "/app/result.txt", "content": "answer=0\n"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc3", "edit_file", json.dumps({"path": "/app/result.txt", "old_string": "0", "new_string": "4"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="Delivered /app/result.txt with answer=4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc4", "read_file", json.dumps({"path": "/app/result.txt"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="PASS\nVerified /app/result.txt contains answer=4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
        ]

        fake_client = FakeClient(responses)
        orig_create = serve.create_client
        orig_stream = serve.USE_STREAM
        serve.create_client = lambda: fake_client
        serve.USE_STREAM = True
        try:
            session = FakeSession()
            result = await serve.solve(session)
        finally:
            serve.create_client = orig_create
            serve.USE_STREAM = orig_stream

        self.assertEqual(session.files["/app/result.txt"], b"answer=4\n")
        self.assertIn("/app/result.txt", result)
        self.assertTrue(any("VERIFIER-1: PASS" in line for line in session.logs))
        self.assertEqual(len(session.usages), 7)
        # Ensure Gemini extra_content thought signature was preserved in follow-up call
        second_call_msgs = fake_client.chat.completions.calls[1]["messages"]
        assistant_msg = [m for m in second_call_msgs if m.get("role") == "assistant"][0]
        self.assertEqual(
            assistant_msg["tool_calls"][0]["extra_content"],
            {"google": {"thought_signature": "sig123"}},
        )

    async def test_verifier_read_only_blocks_write(self):
        session = FakeSession()
        mcp = serve.MCPRegistry(session)
        out = await serve.execute_tool(
            session,
            mcp,
            "write_file",
            json.dumps({"path": "/app/x.txt", "content": "hi"}),
            read_only=True,
        )
        self.assertIn("disabled in read-only mode", out)
        self.assertNotIn("/app/x.txt", session.files)


class RetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_bounded_planner(self):
        session = FakeSession()
        tool = {"role": "assistant", "content": "", "tool_calls": [
            {"id": "t", "function": {"name": "read_file", "arguments": '{"path":"/app/input"}'}}
        ]}
        session.files["/app/input"] = b"example"
        with patch.object(serve, "call_model", new_callable=AsyncMock) as model:
            model.side_effect = [tool] * serve.PHASE_TURNS["PLANNER"] + [{"role": "assistant", "content": "plan"}]
            result = await serve.run_phase(None, session, serve.MCPRegistry(session),
                                           "PLANNER", "system", "task", serve.READ_ONLY_TOOLS,
                                           "low", 0, read_only=True)
        self.assertEqual(result, "plan")
        self.assertIsNone(model.await_args.args[3])
        self.assertEqual(model.await_count, serve.PHASE_TURNS["PLANNER"] + 1)

    def test_distinct_bash_permissions(self):
        self.assertIn("read-only", serve.READ_ONLY_TOOLS[0]["function"]["description"])
        self.assertIn("write files", serve.WORKER_TOOLS[0]["function"]["description"])

    async def check_failure(self, error, expected_calls, left=21600):
        client = FakeClient([])
        create = AsyncMock(side_effect=error)
        client.chat.completions.create = create
        with patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep:
            with self.assertRaises(type(error)):
                await serve.call_model(client, FakeSession(time_left_sec=left),
                                       [{"role": "user", "content": "test"}], None, "medium")
        self.assertEqual(create.await_count, expected_calls)
        self.assertEqual(sleep.await_count, expected_calls - 1)

    async def test_timeout_limit(self):
        await self.check_failure(TimeoutError(), 3)

    async def test_rate_limit(self):
        await self.check_failure(RuntimeError("RESOURCE_EXHAUSTED"), 5)

    async def test_no_retry_near_deadline(self):
        await self.check_failure(RuntimeError("429"), 1, left=290)
        await self.check_failure(TimeoutError(), 1, left=290)



class DecisionTests(unittest.TestCase):
    def test_decision_destination(self):
        import briefing
        path=briefing.document_path
        self.assertEqual(path("Read guide.docx. Save it as a.docx.", "/filesystem"),"/filesystem/a.docx")
        self.assertEqual(path("a Word document named Form_01.docx, please", "/filesystem"),"/filesystem/Form_01.docx")
        self.assertEqual(path("one memo under " + chr(96) + "output/", "/app/files/docs"),"/app/files/docs/output/Technical_Memorandum.docx")
        self.assertEqual(path("Save as /filesystem/Job Files/a.docx.","/filesystem"),"/filesystem/Job Files/a.docx")
        for s in ("Read a.docx","Save it as ../../a.docx","Save as /etc/a.docx"):
            self.assertIsNone(path(s,"/filesystem"))

    def test_dossier_render(self):
        import briefing,subprocess,sources
        try:
            import docx
        except ImportError:
            self.skipTest("python-docx required")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"index.csv").write_text("extract,original,bytes,status\n001.txt,standard.pdf,100,text\n002.txt,notes.txt,10,text\n")
            (root/"001.txt").write_text("First clause\nMaximum allowance 5 m")
            (root/"002.txt").write_text("Measure the assembly")
            (root/"designio.py").write_text(sources.OUTPUT_HELPERS,encoding="utf8")
            subprocess.run([sys.executable,'-c',briefing.DOSSIER,d],input=b"Use standard.pdf",check=True)
            self.assertIn("Maximum allowance 5 m",(root/"dossier.txt").read_text())
            doc=root/"out"/"example.docx"
            body="# Decision\n## Basis\n|key|value|\n|---|---|\n|width|5 m|\n"+"verified calculation\n"*20
            subprocess.run([sys.executable,'-c',briefing.RENDER,str(doc),d],input=body.encode(),check=True)
            self.assertEqual(docx.Document(doc).tables[0].cell(1,1).text,"5 m")



class RecordTests(unittest.IsolatedAsyncioTestCase):
    def test_explicit_targets(self):
        import briefing,design
        self.assertEqual(briefing.document_path("Save the finished record as /filesystem/R.docx","/filesystem"),"/filesystem/R.docx")
        self.assertEqual(design.destination("Export output/build.py to output/results.ifc"),"output/build.py")
        self.assertEqual(design.destination("Submit "+chr(96)+"submission/site.ifc"+chr(96)),"submission/site.ifc")
        for s in ("../output/run.py","/not/output/run.py","output/../bad.ifc"):
            self.assertIsNone(design.destination(s))

    async def test_application_evidence(self):
        import records
        catalog=[dict(name="app_"+name,server="app",inputSchema={"properties":{"request":{}}})
                 for name in ("list_pages","get_page","create_page")]
        async def call(s,n,params):
            self.assertEqual(s,"app")
            if n=="app_list_pages":
                data={"pages":[dict(id=1,title="Goals"),dict(id=3,title="Water pressure")]}
                return json.dumps({"content":[{"text":json.dumps(data)}]})
            self.assertEqual(n,"app_get_page")
            return json.dumps({"structuredContent":{"page":{"content":"Doc "+str(params["request"]["id"])}}})
        text=await records.collect(SimpleNamespace(catalog=catalog,_call=call),"check water pressure")
        self.assertLess(text.index("Doc 3"),text.index("Doc 1"))

    def test_export_script(self):
        import design,subprocess,hashlib
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"doc.ifc"
            p.write_text("ISO-10303-21;\n#1=IFCBUILDING('id');\nEND-ISO-10303-21;")
            cmd=[sys.executable,'-c',design.CHECK,str(p)]
            subprocess.run(cmd+['initial'],check=True)
            self.assertNotEqual(subprocess.run(cmd+[hashlib.sha256(p.read_bytes()).hexdigest()],capture_output=True).returncode,0)


if __name__ == "__main__":
    unittest.main()
