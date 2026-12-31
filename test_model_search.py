import json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import model_search

class Discovery(unittest.TestCase):
    def test_variants(self):
        self.assertIn("FS 6032",model_search.aliases("FS6032"))
        self.assertIn("RAAA0C01B39B",model_search.aliases("RA-AA0C01B39B"))
        self.assertIn("C034.455.16.087.01",model_search.aliases("C034-455-16-087-01"))
        self.assertEqual(model_search.aliases("024761"),[])
    def test_distinct_references(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            models={s:dict(brand="Fossil",name="Blue Dive 42mm") for s in ["FS6030","FS6032","AA-100","AA100"]}
            (root/"models.json").write_text(json.dumps(models))
            rows=[dict(sku=s,ask=100) for s in models]
            (root/"SEARCH.json").write_text(json.dumps(rows))
            (root/"RESALE.json").write_text(json.dumps(dict(models=rows)))
            model_search.enrich(root)
            a,b,c,e=json.loads((root/"SEARCH.json").read_text())
            self.assertNotEqual(a["collection_query"],b["collection_query"])
            self.assertEqual(c["search_variants"],[])
            self.assertEqual(e["search_variants"],[])
            self.assertEqual(json.loads((root/"RESALE.json").read_text())["models"][1]["sku"],"FS6032")
