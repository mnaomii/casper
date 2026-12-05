import os

# set, not setdefault: tests hard-code "test-token", and a BVL_TOKEN left in the shell made them fail or hang
os.environ["BVL_TOKEN"] = "test-token"
os.environ["BVL_SALT"] = "test-salt"
