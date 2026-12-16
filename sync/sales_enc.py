"""sales.json -> sales.enc.json (AES-GCM, PBKDF2-SHA256 kulcs az admin kódból).
A só és az iteráció marad a régi, így a telefonokon tárolt kulcs továbbra is működik."""
import sys, os, json, base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

HERE = os.path.dirname(os.path.abspath(__file__))
b64e = lambda b: base64.b64encode(b).decode()
b64d = base64.b64decode


def key_for(code, salt, it):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=it).derive(code.encode())


def enc(key, text):
    iv = os.urandom(12)
    return {'iv': b64e(iv), 'ct': b64e(AESGCM(key).encrypt(iv, text.encode(), None))}


def dec(key, part):
    return AESGCM(key).decrypt(b64d(part['iv']), b64d(part['ct']), None).decode()


def main(src, out):
    sec = json.load(open(os.path.join(HERE, 'admin_secret.json')))
    salt, it = b64d(sec['salt']), int(sec['iter'])
    key = key_for(sec['code'], salt, it)
    doc = {'v': 1, 'salt': sec['salt'], 'iter': it,
           'check': enc(key, 'BUKO-OK'),
           'data': enc(key, open(src, encoding='utf-8').read())}
    txt = json.dumps(doc, separators=(',', ':'))
    open(out, 'w').write(txt)
    print(f"titkosítva -> sales.enc.json {len(txt)} byte")


if __name__ == '__main__':
    main(*sys.argv[1:])
