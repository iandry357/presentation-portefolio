"""Mesures du niveau A (texte seul), par document puis agrégées.
- masquage d'entité : tous les caractères alphanumériques d'une entité sensible couverts (catégorie ignorée) ;
  couverture incomplète = fuite partielle
- rappel strict / partiel par famille, sur les détections brutes (avant fusion)
- précision sur les détections fusionnées (une détection posée sur une entité neutre n'est pas comptée)
- sur-masquage : caractères alphanumériques masqués hors entités annotées ; valeurs non sensibles touchées (XFUND)
"""


def _alnum(texte, debut, fin):
    return [i for i in range(debut, fin) if texte[i].isalnum()]


def _chevauche(d, e):
    return d.debut < e["fin"] and e["debut"] < d.fin


def masque(longueur, detections):
    m = [False] * longueur
    for d in detections:
        for i in range(d.debut, d.fin):
            m[i] = True
    return m


def etat_masquage(texte, m, e):
    positions = _alnum(texte, e["debut"], e["fin"])
    couverts = sum(m[i] for i in positions)
    if couverts == len(positions):
        return "masquee"
    return "partielle" if couverts else "fuite"


def mesurer_document(doc, brutes, fusionnees):
    texte = doc["texte"]
    m = masque(len(texte), brutes)
    sensibles = [e for e in doc["entites"] if e["statut"] == "sensible"]
    neutres = [e for e in doc["entites"] if e["statut"] == "neutre"]
    non_sensibles = [e for e in doc["entites"] if e["statut"] == "non_sensible"]

    entites = []
    for e in sensibles:
        meme_famille = [d for d in brutes if d.famille == e["famille"]]
        entites.append({"id": doc["id"], "code": e["code"], "famille": e["famille"], "origine": e.get("origine"),
                        "texte": e["texte"], "etat": etat_masquage(texte, m, e),
                        "strict": any(d.debut == e["debut"] and d.fin == e["fin"] for d in meme_famille),
                        "partiel": any(_chevauche(d, e) for d in meme_famille)})

    vp = sum(any(_chevauche(d, e) for e in sensibles) for d in fusionnees)
    fp = sum(not any(_chevauche(d, e) for e in sensibles + neutres) for d in fusionnees)

    annote = [False] * len(texte)
    for e in doc["entites"]:
        for i in range(e["debut"], e["fin"]):
            annote[i] = True
    hors = [i for i, c in enumerate(texte) if c.isalnum() and not annote[i]]

    touchees = [e for e in non_sensibles if any(m[i] for i in _alnum(texte, e["debut"], e["fin"]))]
    return {"entites": entites, "vp": vp, "fp": fp,
            "hors_total": len(hors), "hors_masques": sum(m[i] for i in hors),
            "non_sensibles": len(non_sensibles), "non_sensibles_touches": len(touchees),
            "non_sensibles_touchees": [{"origine": e.get("origine") or "-",
                                        "codes": sorted({d.code for d in brutes if _chevauche(d, e)})}
                                       for e in touchees]}


def _resume(entites):
    n = len(entites)

    def taux(condition):
        return round(sum(1 for e in entites if condition(e)) / n, 4) if n else None
    return {"n": n, "masquage": taux(lambda e: e["etat"] == "masquee"),
            "partielles": taux(lambda e: e["etat"] == "partielle"),
            "rappel_strict": taux(lambda e: e["strict"]), "rappel_partiel": taux(lambda e: e["partiel"])}


def agreger(mesures, cles=("famille",)):
    entites = [e for m in mesures for e in m["entites"]]

    def somme(k):
        return sum(m[k] for m in mesures)

    def ratio(a, b):
        return round(a / b, 4) if b else None
    resultat = {**_resume(entites),
                "precision": ratio(somme("vp"), somme("vp") + somme("fp")),
                "sur_masquage_hors_entites": ratio(somme("hors_masques"), somme("hors_total")),
                "sur_masquage_non_sensibles": ratio(somme("non_sensibles_touches"), somme("non_sensibles"))}
    for cle in cles:
        groupes = {}
        for e in entites:
            groupes.setdefault(e[cle] or "-", []).append(e)
        resultat[f"par_{cle}"] = {k: _resume(v) for k, v in sorted(groupes.items())}
    return resultat