import secrets

# Fără 0/O și 1/I, ca un cod citit de pe ecran sau dictat să nu fie confundat.
ALFABET_COD = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
GRUPURI_COD = 3
LUNGIME_GRUP = 4


def genereaza_cod_bilet() -> str:
    """Cod unic de bilet, de forma UC-7F3K-2Q9M-XH4P.

    Este generat cu `secrets` (sursă criptografică), nu cu `random`, deci nu poate fi
    prezis din codurile emise anterior. 12 caractere din 32 înseamnă 60 de biți aleatori:
    un cod valid nu poate fi ghicit prin încercări. Unicitatea o garantează baza de date
    (UNIQUE pe tickets.code).
    """
    grupuri = (
        "".join(secrets.choice(ALFABET_COD) for _ in range(LUNGIME_GRUP))
        for _ in range(GRUPURI_COD)
    )
    return "UC-" + "-".join(grupuri)
