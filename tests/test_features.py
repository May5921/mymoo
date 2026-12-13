import tempfile, unittest, base64, io
from pathlib import Path
from PIL import Image
from cryptography.fernet import Fernet
from backend.storage import Store
from backend import custom_models as cm, images as im

class FeaturesTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.store=Store(Path(d.name)/"test.db")
        self.a=self.store.create("alice","longpassword")["id"]
        self.b=self.store.create("bob","otherpassword")["id"]
        self.cipher=Fernet(Fernet.generate_key())
        self.endpoints=["https://example.com/v1/chat/completions"]
        self.p={"name":"Test","endpoint":self.endpoints[0],"model":"m","key":"test-secret","vision":True}
    def test_isolation_and_encryption(self):
        mid=cm.save_model(self.store,self.a,self.p,self.endpoints,self.cipher)
        self.assertEqual(cm.resolve(self.store,self.a,mid,self.endpoints,self.cipher)["key"],"test-secret")
        self.assertIsNone(cm.resolve(self.store,self.b,mid,self.endpoints,self.cipher))
        self.assertEqual(cm.list_models(self.store,self.b,self.endpoints),[])
        self.assertNotIn("key",cm.list_models(self.store,self.a,self.endpoints)[0])
        with self.store.db() as c:self.assertNotIn(b"test-secret",c.execute("SELECT secret FROM custom_models").fetchone()[0])
        with self.assertRaises(ValueError):cm.delete_model(self.store,self.b,mid)
        cm.delete_model(self.store,self.a,mid)
        self.assertIsNone(cm.resolve(self.store,self.a,mid,self.endpoints,self.cipher))
    def test_endpoint_and_rotation(self):
        with self.assertRaises(ValueError):cm.save_model(self.store,self.a,dict(self.p,endpoint="https://127.0.0.1"),self.endpoints,self.cipher)
        mid=cm.save_model(self.store,self.a,self.p,self.endpoints,self.cipher)
        with self.assertRaises(ValueError):cm.resolve(self.store,self.a,mid,self.endpoints,Fernet(Fernet.generate_key()))
        self.assertIsNone(cm.resolve(self.store,self.a,mid,[],self.cipher))
        with self.assertRaises(ValueError):cm.save_model(self.store,self.a,dict(self.p,id=mid,endpoint="https://other.example",key=""),self.endpoints+["https://other.example"],self.cipher)
    def test_images(self):
        out=io.BytesIO();Image.new("RGB",(32,32),"blue").save(out,"PNG")
        mid=im.save(self.store,self.a,base64.b64encode(out.getvalue()).decode())
        self.assertEqual(im.get(self.store,self.a,mid)[0],"image/jpeg")
        self.assertIsNone(im.get(self.store,self.b,mid))
        m=[{"role":"user","content":"describe","images":[mid]}]
        with self.assertRaises(ValueError):im.materialize(self.store,self.b,m,True)
        with self.assertRaises(ValueError):im.materialize(self.store,self.a,m,False)
        self.assertTrue(im.materialize(self.store,self.a,m,True)[0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        with self.assertRaises(ValueError):im.save(self.store,self.a,"bad")
