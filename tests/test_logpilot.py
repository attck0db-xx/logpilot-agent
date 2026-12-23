import json
import subprocess
import sys
import unittest
from datetime import datetime,timedelta
from pathlib import Path

import logpilot as lp

ROOT=Path(__file__).resolve().parents[1]
EXAMPLES=ROOT/"examples"
def read(name):
    return (EXAMPLES/name).read_text(encoding="utf-8")

LINES=read("firewall.syslog").splitlines()
GOLD=json.loads(read("expected.json"))
MANUAL=json.loads(read("manual.json"))
PROPOSAL=read("candidate.json")
EVENTS, ERRORS=lp.parse_batch(LINES)


class Extraction(unittest.TestCase):
    def test_normal_fields(self):
        self.assertEqual(len(EVENTS),10)
        self.assertEqual(ERRORS,{})
        self.assertEqual(EVENTS[1]["source.ip"],"192.0.2.11")
        self.assertEqual(EVENTS[1]["log.syslog.hostname"],"fw-lab")
        self.assertEqual(EVENTS[1]["destination.port"],443)

    def test_bad_values_go_to_error_rows(self):
        sample=LINES[0]
        bad=[sample.replace("443","65536"),sample.replace("443","-1"),
             sample.replace("192.0.2.11","999.0.0.1"),sample.replace("+08:00",""),
             sample+" src=192.0.2.11",sample.replace("src=","source="),
             sample.replace("<134>1","<13>1"),sample+' extra="unfinished']
        ok,errors=lp.parse_batch(bad+[sample])
        self.assertEqual(set(errors),set(range(1,len(bad)+1)))
        self.assertEqual(list(ok),[len(bad)+1])

    def test_quoted_field_and_order(self):
        a=lp.parse_line(LINES[0].replace("dpt=443 action=deny",'action="deny" note="two words" dpt=443'))
        self.assertEqual(a,EVENTS[1])

    def test_unsupported_version_preserved_for_review(self):
        row=lp.parse_line(LINES[0].replace("ver=v1","ver=v9"))
        self.assertEqual(lp.normalize(row,lp.BASE)["event.type"],[])


class Mapping(unittest.TestCase):
    def test_no_overwrite(self):
        before=lp.BASE.copy()
        new=lp.candidate(PROPOSAL,EVENTS,MANUAL)
        self.assertEqual(before,lp.BASE)
        for n in range(1,6):
            self.assertEqual(lp.normalize(EVENTS[n],new),lp.normalize(EVENTS[n],lp.BASE))

    def test_unknown_preserved(self):
        new=lp.candidate(PROPOSAL,EVENTS,MANUAL)
        row=lp.normalize(EVENTS[10],new)
        self.assertEqual(row["event.action"],"inspect")
        self.assertEqual(row["event.type"],[])

    def test_wrong_meaning_or_reference_rejected(self):
        for text in [PROPOSAL.replace("denied","allowed"),PROPOSAL.replace("F-04","F-03"),
                     PROPOSAL.replace("review","denied"),PROPOSAL.replace("inspect","block"),
                     PROPOSAL.replace('"version":"v2"','"version":"v1"')]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                lp.candidate(text,EVENTS,MANUAL)

    def test_invalid_candidate(self):
        for text in ["{}", "[]","not json", '[{"a":1,"a":2}]', "[null]",
                     PROPOSAL.replace('"ref":""','"ref":"","code":"x"')]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                lp.candidate(text,EVENTS,MANUAL)

    def test_brief_omits_raw_log(self):
        text=lp.make_brief(EVENTS,MANUAL)
        self.assertIn("inspect",text)
        self.assertNotIn("192.0.2.",text)
        self.assertNotIn("fw-lab",text)


class Replay(unittest.TestCase):
    def test_regression(self):
        reports=lp.compare(LINES,GOLD,MANUAL,PROPOSAL)
        old,wrong,fixed=reports.values()
        self.assertEqual([x["source_hits"] for x in reports.values()],[1,1,2])
        self.assertEqual(wrong["assigned"],fixed["assigned"])
        self.assertEqual(old["missing_sources"],["192.0.2.21"])
        self.assertEqual(fixed["review"],[10])
        self.assertEqual([x["decision"] for x in reports.values()],["退回","退回","可送审"])

    def test_60_seconds_inclusive_and_out_of_order(self):
        row=lp.normalize(EVENTS[1],lp.BASE)
        def at(s):
            t=datetime.fromisoformat(row["@timestamp"])+timedelta(seconds=s)
            return {**row, "@timestamp":t.isoformat()}
        self.assertEqual(lp.alert_sources([at(60),at(20),at(0)]),["192.0.2.11"])
        self.assertEqual(lp.alert_sources([at(61),at(20),at(0)]),[])

    def test_review_all_cannot_pass(self):
        review=PROPOSAL.replace("denied","review").replace("F-04","")
        config=lp.candidate(review,EVENTS,MANUAL)
        self.assertEqual(lp.replay(EVENTS,{},config,GOLD)["decision"],"退回")

    def test_invalid_line_blocks_acceptance(self):
        config=lp.candidate(PROPOSAL,EVENTS,MANUAL)
        events,errors=lp.parse_batch(LINES+["invalid"])
        self.assertEqual(lp.replay(events,errors,config,GOLD)["decision"],"退回")

    def test_extra_alert_source_rejected(self):
        config=lp.candidate(PROPOSAL,EVENTS,MANUAL)
        gold={**GOLD,"sources":["192.0.2.11"]}
        result=lp.replay(EVENTS,{},config,gold)
        self.assertEqual(result["decision"],"退回")
        self.assertEqual(result["extra_sources"],["192.0.2.21"])

    def test_cli(self):
        for args in [["demo"],["check","examples/candidate.json"],["parse","examples/firewall.syslog"],["brief"]]:
            run=subprocess.run([sys.executable,"-m","logpilot",*args],cwd=ROOT,
                               capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertTrue(run.stdout.strip())


if __name__=="__main__":
    unittest.main()
