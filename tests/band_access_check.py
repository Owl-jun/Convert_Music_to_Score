import base64
import json
import tempfile
import unittest
from pathlib import Path
from werkzeug.test import Client
from werkzeug.wrappers import Response

# Run in fresh process: configure registers guards on the same Flask application.
import band_server
import app

class BandServerTests(unittest.TestCase):
    def test_security_isolation(self):
        old_root=app.root
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            auth=root/"auth.json"
            auth.write_text(json.dumps({"owner":band_server.digest("owner-test"),"node":band_server.digest("node-test")}))
            previous_guards=list(app.app.before_request_funcs.get(None,[]))
            previous_headers=list(app.app.after_request_funcs.get(None,[]))
            old_hosts=app.app.config["TRUSTED_HOSTS"]
            try:
                server=band_server.configure(["test.example"],root/"projects",auth)
                c=Client(server,Response)
                def headers(user,pw):
                    return {"Authorization":"Basic "+base64.b64encode(f"{user}:{pw}".encode()).decode()}
                self.assertEqual(c.get("/",base_url="https://test.example").status_code,401)
                self.assertEqual(c.get("/projects",headers=headers("node","wrong"),base_url="https://test.example").status_code,401)
                r=c.get("/projects",headers=headers("node","node-test"),base_url="https://test.example")
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.get_json(),[])
                self.assertEqual(r.headers["Cache-Control"],"private, no-store")
                self.assertEqual(c.get("/projects",headers=headers("node","node-test"),base_url="https://wrong.example").status_code,400)
                h=dict(headers("node","node-test"),**{"X-Local":"1"})
                self.assertEqual(c.delete("/projects/00000000-0000-0000-0000-000000000000",headers=h,base_url="https://test.example").status_code,403)
                # No request can read a project stored only in the personal tree.
                self.assertEqual(c.get("/projects/65d5f4dc-804c-4513-9eb4-aaf136146c10",headers=h,base_url="https://test.example").status_code,404)
                self.assertEqual(c.post("/projects",headers=dict(h,Origin="https://wrong.example"),base_url="https://test.example").status_code,403)
            finally:
                app.root=old_root
                app.app.before_request_funcs[None]=previous_guards
                app.app.after_request_funcs[None]=previous_headers
                app.app.config["TRUSTED_HOSTS"]=old_hosts
                # Restore test registration guard state for other tests.
                app.app._got_first_request=False

if __name__ == '__main__':
    unittest.main()
