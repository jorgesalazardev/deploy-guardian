"""Registro de reglas: cada regla es una función pura evaluate(data, ctx) -> list[Finding]."""

from guardian.rules import gd001_s3, gd002_sg, gd003_iam, gd004_cost, gd005_stateful

RULES = (gd001_s3, gd002_sg, gd003_iam, gd004_cost, gd005_stateful)
