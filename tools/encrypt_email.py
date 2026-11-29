"""Zašifruje e-mailovou adresu pro config/subscriptions.json.

  python tools/encrypt_email.py jmeno@example.cz

Vypíše hodnotu "enc:…" pro pole "email" odběru. Šifruje se veřejným klíčem
config/public_key.pem (RSA-OAEP/SHA-256); dešifrovat umí jen sběr na GitHubu
se soukromým klíčem v Secrets (SUBSCRIPTIONS_PRIVATE_KEY).

Příklad odběru:
  {"id": "obec-denne", "name": "Obec Dřínov", "frequency": "denne", "email": "enc:…"}
frequency: ihned | denne | tydne (tydne = v pondělí)
"""
import base64
import pathlib
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = pathlib.Path(__file__).resolve().parent.parent
key = serialization.load_pem_public_key((ROOT / "config" / "public_key.pem").read_bytes())
ct = key.encrypt(sys.argv[1].strip().encode(), padding.OAEP(
    mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
print("enc:" + base64.b64encode(ct).decode())
