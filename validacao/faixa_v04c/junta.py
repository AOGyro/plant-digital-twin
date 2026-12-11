"""Junta uma configuração base (variab, deriva) com as calibrações por espécie.

Uso: python junta.py <base.json> <pasta_prefixo> <saida.json>
     (lê <pasta_prefixo><Espécie>/calibrado.json para cada espécie que existir)
"""
import json, sys, os
base, pref, saida = sys.argv[1:4]
g = json.load(open(base, encoding="utf-8")); g = g.get("config", g)
out = {"variab": g["variab"], "deriva": g["deriva"], "prm": dict(g["prm"]), "v_ap": dict(g["v_ap"]),
       "medida": dict(g.get("medida", {}))}
for e in ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]:
    f = pref + e + "/calibrado.json"
    if os.path.exists(f):
        c = json.load(open(f, encoding="utf-8"))["config"]
        out["prm"][e] = c["prm"][e]; out["v_ap"][e] = c["v_ap"][e]
        if "medida" in c:
            out["medida"][e] = c["medida"][e]
json.dump(out, open(saida, "w", encoding="utf-8"), indent=1)
print(json.dumps(out["variab"]), out["deriva"], out["v_ap"])
