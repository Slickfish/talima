"""CL: learning from confirmed outcomes, inside the audit trail (run/specs/CL.md).

What is here reads the store through the label ledger (`labels.py`) and through nothing else: a label is a
confirmed act's verdict on one claim, never an extracted claim, a citation flag or an unconfirmed answer
(tests/test_cl0_guards.py holds the package to it).
"""
