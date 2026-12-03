import base64, json
from Crypto.Cipher import AES

acct  = "F59FF4E73587EC7B"          # dari options.txt
CONST = "X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y"

seed = (acct + acct).encode()
key  = bytes(a ^ b for a, b in zip(seed, CONST.encode()))[:16]

raw = open("file.ent", "rb").read().split(b"Version2", 1)[1].strip()
cipher = AES.new(key, AES.MODE_CFB, key)
ent = json.loads(cipher.decrypt(base64.b64decode(raw)))