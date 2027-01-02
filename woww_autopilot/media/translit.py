"""Telugu script -> Tenglish (Telugu written in English letters, the way people type it in
comments), for word-by-word captions that match exactly what the narrator says."""

VOWELS = {"అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo", "ఋ": "ru", "ఎ": "e", "ఏ": "e",
          "ఐ": "ai", "ఒ": "o", "ఓ": "o", "ఔ": "au"}
SIGNS = {"ా": "aa", "ి": "i", "ీ": "ee", "ు": "u", "ూ": "oo", "ృ": "ru", "ె": "e", "ే": "e", "ై": "ai",
         "ొ": "o", "ో": "o", "ౌ": "au"}
CONSONANTS = {"క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh", "ఙ": "n", "చ": "ch", "ఛ": "chh", "జ": "j", "ఝ": "jh",
              "ఞ": "ny", "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n", "త": "th", "థ": "th", "ద": "d",
              "ధ": "dh", "న": "n", "ప": "p", "ఫ": "ph", "బ": "b", "భ": "bh", "మ": "m", "య": "y", "ర": "r",
              "ఱ": "r", "ల": "l", "ళ": "l", "వ": "v", "శ": "sh", "ష": "sh", "స": "s", "హ": "h"}
VIRAMA, ANUSVARA, VISARGA = "్", "ం", "ః"
LABIALS = {"ప", "ఫ", "బ", "భ", "మ"}


def tenglish(word: str) -> str:
    """One Telugu word (may contain punctuation or English) -> capitalised Tenglish."""
    out, chars = [], list(word)
    for i, ch in enumerate(chars):
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if ch in CONSONANTS:
            out.append(CONSONANTS[ch])
            if nxt not in SIGNS and nxt != VIRAMA:
                out.append("a")      # inherent vowel
        elif ch in SIGNS:
            out.append(SIGNS[ch])
        elif ch in VOWELS:
            out.append(VOWELS[ch])
        elif ch == ANUSVARA:
            out.append("m" if not nxt or nxt in LABIALS or not ("\u0c00" <= nxt <= "\u0c7f") else "n")
        elif ch == VISARGA:
            out.append("h")
        elif ch in (VIRAMA, "\u200c", "\u200d"):
            continue
        elif "\u0c00" <= ch <= "\u0c7f":
            continue                 # other Telugu marks
        else:
            out.append(ch)
    text = "".join(out)
    # simplify a few spellings people never type
    for a, b in (("aaa", "aa"), ("thth", "tt"), ("chch", "cch")):
        text = text.replace(a, b)
    return text[:1].upper() + text[1:]
