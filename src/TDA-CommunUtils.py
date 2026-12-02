from datetime import datetime
from datetime import date
import os
import re
import unicodedata

class StrUtils:
    SKIP_VALUE = object()

    # ------------------------------
    # Version : 1.0
    # Date modification : 2025-11-19
    # ------------------------------

    # Dictionnaire des remplacements courants
    MAP_UTF8_TO_CP1252 = {
        "é": chr(130),
        "è": chr(138),
        "à": chr(133),
        "ç": chr(135),
        "ê": chr(136),
        "ë": chr(137),
        "î": chr(140),
        "ï": chr(139),
        "ô": chr(147),
        "ö": chr(148),
        "ù": chr(151),
        "û": chr(150),
        "ü": chr(154),
        "Ö": chr(153),
        "Ü": chr(154)
    }    

    MAP_SANS_ACCENT = {
            # a
            "à": "a", "â": "a", "ä": "a", "á": "a", "ã": "a", "å": "a",
            # e
            "é": "e", "è": "e", "ê": "e", "ë": "e", "ẽ": "e", "ė": "e",
            # i
            "î": "i", "ï": "i", "ì": "i", "í": "i", "ĩ": "i",
            # o
            "ô": "o", "ö": "o", "ò": "o", "ó": "o", "õ": "o",
            # u
            "û": "u", "ü": "u", "ù": "u", "ú": "u", "ũ": "u",
            # y
            "ÿ": "y", "ý": "y",
            # c / n
            "ç": "c",
            "ñ": "n",
            # ligatures / divers
            "œ": "oe",
            "æ": "ae",
            # guillemets/apostrophes typographiques
            "’": "'", "“": '"', "”": '"'
    }    

    # --------------------------------------------
    # Ajuste une chaîne à une longueur exacte :
    # - Tronque si elle est trop longue
    # - Ajoute des espaces si elle est trop courte
    # Si c'est une liste ou un tuple, on join
    # --------------------------------------------
    @staticmethod
    def fitString(text, length: int) -> str:
        if isinstance(text, (list, tuple)):
            text = ", ".join(str(x) for x in text)

        # None -> chaîne vide, sinon cast en str
        if text is None:
            text = ""
        else:
            text = str(text)

        returnText = text[:length].ljust(length)
        return returnText

    # ------------------------------------------------------
    # Renvoie le caractère `char` répété `count` fois.
    # Si `char` est vide ou None → retourne une chaîne vide.
    # ------------------------------------------------------
    @staticmethod
    def repeatChar(char: str, count: int) -> str:
        if not char:
            return ""
        return str(char)[0] * max(0, int(count))
    
    # ----------------------
    # passe 3,1415 en 3.1415
    # ----------------------
    @staticmethod
    def convertFrDecimal2UsDecimal(v):
        if isinstance(v, str) and "," in v:
            return v.replace(",", ".")
        return v
    
    # ---------------------------------------------------------------------------
    # retourn un tableau à partir d'une chaîne de caractères 122,251 => [122,251]
    # ---------------------------------------------------------------------------    
    @staticmethod
    def parseIntList(value: str):
        # Supprime les espaces autour
        value = value.strip()

        # Chaîne vide → liste vide
        if value == "":
            return []

        # Sépare par virgule, supprime espaces, convertit en int
        tab = [int(x.strip()) for x in value.split(";") if x.strip() != ""]
        return tab
    
    # -----------------------------------
    # Renvoi la date time sous format ISO
    # -----------------------------------
    @staticmethod
    def nowISO():
        return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    
    # -----------------------------------
    # Renvoi la date time sous format ISO
    # -----------------------------------    
    @staticmethod
    def convertOuiNon2ON(value):
        if value is None:
            return ""
        v = value.strip().upper()
        if v == "OUI":
            return "O"
        if v == "NON":
            return "N"
        return ""

    @staticmethod
    def convertYesNoToBit(value):
        """Convertit YES/NO en 1/0 et refuse toute autre valeur."""
        normalized = str(value).strip().upper()
        if normalized == "YES":
            return 1
        if normalized == "NO":
            return 0
        raise ValueError(f"Valeur YES/NO invalide : {value!r}")

    # -----------------------------------
    # Normalise le sens de deroulement
    # -----------------------------------
    @staticmethod
    def normalizeNormal2Oui(value):
        if value is None:
            return ""
        v = str(value).strip()
        if v == "":
            return ""
        if v.upper() == "NORMAL":
            return "O"
        return "N"

    # ------------------------------------
    # Renvoi la date sous forme AAAA-MM-DD
    # ------------------------------------    
    @staticmethod
    def GetCurrentDateOnly():
        return datetime.now().strftime("%Y-%m-%d")

    # -----------------------------------
    # Renvoi l'heure sous format HH:MM:SS
    # -----------------------------------    
    @staticmethod
    def GetCurrentTimeOnly():
        return datetime.now().strftime("%H:%M:%S")


    # ---------------------------------------------
    # Convertit les accents UTF-8 → CP1252 (ANSI)
    # ---------------------------------------------
    @staticmethod
    def convertUTF8ToCP1252(s):
        if s is None:
            return ""
        
        if isinstance(s, (int,float)):
            return s
        
        if not isinstance(s, (str)):
            return s

        # Remplacements
        out = s
        for utf8_char, cp1252_char in StrUtils.MAP_UTF8_TO_CP1252.items():
            out = out.replace(utf8_char, cp1252_char)

        return out

    # -----------------------
    # remove pourcentage sign
    # -----------------------    
    @staticmethod
    def RemovePourcentageSigne(s):
        if s is None:
            return ""
        val = str(s).strip()
        if val.upper() == "N.C.":
            return ""
        val = val.replace("%", "")
        val = val.strip()
        val = StrUtils.convertFrDecimal2UsDecimal(val)
        return val
    
    # --------------------------------------------------------------
    # string normalization, remove accent, every thing in lower case
    # --------------------------------------------------------------
    @staticmethod
    def StrNormalization(s):
        _TRANSLATE = str.maketrans(StrUtils.MAP_SANS_ACCENT)
        
        if s is None:
            s = ""
        s = str(s).strip().lower()
        s = s.translate(_TRANSLATE)
        return s
    
    # -------------------------------
    # float to String with 2 decimals
    # -------------------------------
    @staticmethod
    def float2Str2Dec(x):
        if x is None:
            return ""
        return f"{float(x):.2f}"
    
    # -------------------------------
    # 1 200 => 1200
    # -------------------------------
    @staticmethod
    def removeSpaceFromThousand(s):
        if s is None:
            return ""
        
        s = s.replace(' ','')
        return s
    
    # ------------------------------------------
    # renvoi la requête SQL prête à être exécuté
    # ------------------------------------------
    @staticmethod
    def getComposedSqlQuery(sqlText, sqlParams):

        if sqlText is None:
            return "mistmatch list"

        # compte les placeholders (simple: chaque '?' est un placeholder)
        nb_q = str(sqlText).count("?")
        if sqlParams is None:
            sqlParams = []

        if nb_q != len(sqlParams):
            return "mistmatch list"

        def to_sql_literal(v):
            if v is None:
                return "NULL"
            if isinstance(v, bool):
                return "1" if v else "0"
            if isinstance(v, (int, float)):
                return str(v)
            # fallback string
            s = str(v)
            s = s.replace("'", "''")  # escape SQL standard
            return f"'{s}'"

        out_parts = []
        chunks = str(sqlText).split("?")
        for i, chunk in enumerate(chunks):
            out_parts.append(chunk)
            if i < len(chunks) - 1:
                out_parts.append(to_sql_literal(sqlParams[i]))

        sqlQuery = "".join(out_parts)
        return sqlQuery
    
    # ------------------------------------------
    # test via regex si c'est un numerique
    # ------------------------------------------   
    @staticmethod
    def isNumeric(s: str) -> bool:
        if s is None:
            return False
        re_num = re.compile(r'^[+-]?\d+(?:[.,]\d+)?$')
        return bool(re_num.fullmatch(str(s).strip()))


    # ------------------------------------------
    # renvoi None si non numerique
    # ------------------------------------------
    @staticmethod
    def removeNotNumericValue(s):
        if StrUtils.isNumeric(s):   # <- appel correct
            return s
        return None
    
    
    # ------------------------------------------
    # Normalizee POSEE, RELEVEE
    # ------------------------------------------
    @staticmethod
    def normalizePoseeRelevee(s):
        if s is None:
            return None

        s = str(s).strip().upper()
        if s == "":
            return None

        if s[0] == 'P':
            return "POSEE"
        elif s[0] == 'R':
            return "RELEVEE"
        else:
            return None
        
    # ------------------------------------------
    # Remove accent
    # ------------------------------------------
    @staticmethod
    def removeAccent(s):
        if (s is None) or (s == ''):
            return None

        # Nettoyage
        s = str(s).strip().upper()

        # Décomposition + suppression des diacritiques
        s = unicodedata.normalize("NFD", s)
        s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")

        # Garantie "ANSI 1 octet" => ASCII pur (aucun caractère > 0x7F)
        # (avec les accents supprimés, on ne perd normalement rien)
        s = s.encode("ascii", "ignore").decode("ascii")
        
        return s
        
    # --------------------------------------------------------
    # Merge all space into 1 space (CRLF, TAB, multiple space)
    # --------------------------------------------------------
    @staticmethod
    def replaceCrLfBySpace(s):
        if s is None:
            return ""
        return re.sub(r"\s+", " ", str(s)).strip()
    
    # --------------------------------------------------------
    # Merge all space into 1 space (CRLF, TAB, multiple space)
    # --------------------------------------------------------
    @staticmethod
    def excelDate2IrisDate(excel_day: int) -> int:
        if (excel_day is None) or (excel_day == '') :
            return None
        
        excel_day = int(excel_day)
        OFFSET_EXCEL_TO_IRIS = 21548  # 1899-12-30 - 1840-12-31 en jours
        return excel_day + OFFSET_EXCEL_TO_IRIS
    
    # --------------------------------------------------
    # Passe d'une date DD/MM/YYYY à une Date Julien IRIS
    # --------------------------------------------------    
    @staticmethod
    def transformeDDMMYYY2IrisDate(humanDate: str):
        if humanDate is None:
            return StrUtils.SKIP_VALUE

        humanDate = str(humanDate).strip()
        if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", humanDate):
            return StrUtils.SKIP_VALUE

        try:
            d, m, y = map(int, humanDate.split("/"))
            dt = date(y, m, d)
        except (TypeError, ValueError):
            return StrUtils.SKIP_VALUE

        IRIS_EPOCH = date(1840, 12, 31)
        return (dt - IRIS_EPOCH).days
    
    # -------------------------------------------------------------
    # Passe d'un nom de colonne Excel AB à l'index de cette colonne
    # -------------------------------------------------------------    
    @staticmethod
    def excel_col_to_index(col_name: str) -> int:
        col_name = col_name.upper()
        result = 0
        for c in col_name:
            result = result * 26 + (ord(c) - ord('A') + 1)
        return result - 1     
            




