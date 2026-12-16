import argparse
import os
import time
import jwt

KEY = os.environ["JWT_SECRET"]
if len(KEY.encode()) < 32:
    raise RuntimeError("JWT_SECRET needs at least 32 bytes")
ISSUER, AUDIENCE = "scm-4268-lab", "event-desk"


def issue(role):
    return jwt.encode(dict(sub="demo-" + role, role=role, iss=ISSUER,
                           aud=AUDIENCE, exp=int(time.time()) + 900), KEY, algorithm="HS256")


def verify(token):
    return jwt.decode(token, KEY, algorithms=["HS256"], issuer=ISSUER,
                      audience=AUDIENCE, options={"require": ["exp", "sub", "role", "iss", "aud"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["user", "admin"])
    print(issue(parser.parse_args().role))
