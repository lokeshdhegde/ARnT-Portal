"""
Field parsers for the official certificate layouts of the supported platforms.
The same parsers read a certificate the user uploads and the platform's own copy that is
fetched during verification, so both sides of the comparison are read the same way.
Each parser returns only the fields it found ({} when the text is not in that layout).
"""
import re
import unicodedata
from collections import Counter
from typing import Dict, Optional

MONTH_DATE = re.compile(r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}$", re.I)
UDEMY_ID = re.compile(r"UC-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
# Udemy IDs are lowercase hex UUIDs; any other character in that shape is an OCR misreading
UDEMY_ID_AS_READ = re.compile(r"UC-[\w#]{8}-[\w#]{4}-[\w#]{4}-[\w#]{4}-[\w#]{12}", re.I)
OCR_TO_HEX = str.maketrans({"t": "f", "#": "f", "o": "0", "l": "1", "i": "1", "s": "5", "g": "9", "q": "9", "z": "2"})
NPTEL_ID = re.compile(r"(?:E_Certificate/|Ecertificate/\?q=)(NPTEL[A-Z0-9]+)", re.I)
COURSERA_ID = re.compile(r"coursera\.org/(?:verify/|api/certificate\.v1/pdf/)(specialization/|professional-cert/)?(?!speciali)([A-Z0-9]{8,20})\b", re.I)
# Specialization verify URLs wrap mid-word ("…/verify/specializ" … "ation/CODE"); in a two-column
# layout the two halves are not on adjacent lines, so the tail is matched on its own
COURSERA_WRAPPED_SPECIALIZATION = re.compile(r"(?:^|\s)ation/([A-Z0-9]{8,20})\b", re.I | re.M)


def phrase(text: str) -> str:
    """Regex for a fixed phrase that still matches when OCR drops or doubles the spaces between words."""
    return r"\s*".join(re.escape(word) for word in text.split())


def letters(text: str) -> str:
    """Lowercase a-z only, accents removed ("TOPPÉR" -> "topper")."""
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", plain.lower())


# Badge labels NPTEL prints beside the candidate's name (e.g. "TOPPER" + "5%", "Elite + Gold")
COURSERA_BOILERPLATE = re.compile("^(?:" + phrase("has successfully completed") + "|coursera)$", re.I)
NPTEL_BADGES = {"topper", "elite", "gold", "silver", "elitegold", "elitesilver"}


def text_lines(text: str):
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def first_index(lines, pattern, start=0) -> Optional[int]:
    return next((i for i in range(start, len(lines)) if re.search(pattern, lines[i], re.I)), None)


def parse_coursera(text: str) -> Dict[str, str]:
    fields = {}
    wrapped = COURSERA_WRAPPED_SPECIALIZATION.search(text or "")
    m = COURSERA_ID.search(text or "")
    if wrapped:
        kind, code = "specialization/", wrapped.group(1)
    elif m:
        kind, code = m.group(1) or "", m.group(2)
    if wrapped or m:
        fields["cert_id"] = code.upper()
        fields["verification_url"] = f"https://www.coursera.org/verify/{kind}{code.upper()}"

    lines = text_lines(text)
    # Specialization / Professional Certificate: "<name>" / "has successfully completed the online Specialization" / "<program>"
    done = first_index(lines, "^" + phrase("has successfully completed the online"))
    if done:
        # In an edited PDF the replaced name is appended at the end, leaving the date before this line
        if not MONTH_DATE.match(lines[done - 1]):
            fields["name"] = lines[done - 1]
        if done + 1 < len(lines):
            fields["course"] = lines[done + 1]
        return fields

    # Course images: the completion label separates the recipient and wrapped title.
    # This works with OCR's damaged "a 1o week onlinenon-credit" description too.
    completed = first_index(lines, "^" + phrase("has successfully completed") + r"\s*$")
    date_before = first_index(lines, r"(?:" + MONTH_DATE.pattern + r"|^\d{1,2}[/-]\d{1,2}[/-]\d{4}$)")
    if completed is not None and date_before is not None and completed == date_before + 2:
        title = []
        for line in lines[completed + 1:]:
            if re.match(r"^(?:an?\s+.*(?:online|non.?credit)|through\s+coursera|verify\b)", line, re.I):
                break
            if line.lower() != "coursera":
                title.append(line)
        if title:
            fields.update(name=lines[completed - 1], course=" ".join(title), date=lines[date_before])
            return fields

    # Course certificate: "<date>" / "<name>" / "has successfully completed" / "<course, possibly wrapped>" /
    # "an online ... course ..."; OCR may also pick up the "coursera" logo between them
    anchor = first_index(lines, r"^(?:" + phrase("an online") + r"|a\s+\d+\s*[- ]week\s+online)\s*(?:non-credit\s*)?(?:course|project)")
    date = first_index(lines, r"(?:" + MONTH_DATE.pattern + r"|^\d{1,2}[/-]\d{1,2}[/-]\d{4}$)")
    if anchor is None or date is None:
        return fields
    span = [line for line in lines[date + 1:anchor] if not COURSERA_BOILERPLATE.match(line)]
    if len(span) >= 2:
        fields["date"] = lines[date]
        fields["name"] = span[0]
        fields["course"] = " ".join(span[1:])
    return fields


def parse_udemy(text: str) -> Dict[str, str]:
    fields = {}
    ids = ["UC-" + m[3:].lower().translate(OCR_TO_HEX) for m in UDEMY_ID_AS_READ.findall(text or "")]
    ids = [i for i in ids if UDEMY_ID.fullmatch(i)]
    if ids:
        # OCR garbles some of the copies of the ID printed on the certificate; the most common reading wins
        cert_id = Counter(i.lower() for i in ids).most_common(1)[0][0]
        fields["cert_id"] = "UC-" + cert_id[3:]
        fields["verification_url"] = f"https://ude.my/{fields['cert_id']}"

    # "CERTIFICATE OF COMPLETION" / "<course lines>" / "Instructors ..." / "<name>" / "Date ..."
    lines = text_lines(text)
    start = first_index(lines, phrase("CERTIFICATE OF COMPLETION"))
    # OCR sometimes drops the space after a label ("InstructorsAngular University", "DateFeb. 4")
    instructors = first_index(lines, r"^Instructors?", start or 0) if start is not None else None
    date = first_index(lines, r"^Date", instructors or 0) if instructors is not None else None
    if start is not None and instructors is not None and instructors > start + 1:
        fields["course"] = re.sub(r"\s*-\s*$", "", " ".join(lines[start + 1:instructors]))
    if instructors is not None and date is not None and date - 1 > instructors:
        fields["name"] = lines[date - 1]
    return fields


def parse_nptel(text: str) -> Dict[str, str]:
    fields = {}
    m = NPTEL_ID.search(text or "")
    if m:
        fields["cert_id"] = m.group(1).upper()
        fields["verification_url"] = f"https://archive.nptel.ac.in/noc/Ecertificate/?q={fields['cert_id']}"

    lines = text_lines(text)
    awarded = first_index(lines, phrase("certificate is awarded to") + r"\s*$")
    # Cover letter, above the certificate: "Roll No: ..." / optional "To" / "<name>" / address ...
    # Some layouts have no cover letter and print the roll number in the certificate's footer, below the name.
    roll = first_index(lines, r"^Roll\s*No")
    if roll is not None and (awarded is None or roll < awarded):
        # Skip the "To" salutation, including OCR misreadings of it ("To.", "Tk")
        after = [l for l in lines[roll + 1:roll + 3] if len(re.sub(r"[^A-Za-z]", "", l)) > 3]
        if after:
            fields["name"] = after[0]
    # Certificate: "This certificate is awarded to" / "<name in decorative font>" (not every OCR reads it)
    if awarded is not None:
        for candidate in lines[awarded + 1:awarded + 4]:
            if re.search(r"successfully", candidate, re.I):
                break
            if letters(candidate) in NPTEL_BADGES or re.fullmatch(r"\d{1,3}\s*%", candidate.strip()):
                continue
            if len(letters(candidate)) > 3:
                fields["certificate_name"] = candidate
            break
    # Certificate: "for successfully completing the course" / "<course>" / "with a consolidated score of N %"
    course_line = first_index(lines, r"successfully\s*comp\s*l?\s*eting\s*the\s*course")
    if course_line is not None and course_line + 1 < len(lines):
        fields["course"] = lines[course_line + 1]
    score = re.search(phrase("consolidated score of") + r"\s*(\d{1,3})\s*%", text or "", re.I)
    if score:
        fields["score"] = score.group(1) + "%"
    if "name" not in fields and "certificate_name" in fields:
        fields["name"] = fields.pop("certificate_name")  # no cover letter: the certificate's own name is the only copy
    return fields


def parse_credly(text: str) -> Dict[str, str]:
    fields = {}
    short = re.search(r"https?://(?:www\.)?credly\.com/go/([A-Za-z0-9_-]{4,80})\b", text or "", re.I)
    if short:
        fields["verification_url"] = "https://www.credly.com/go/" + short.group(1)
    lines = text_lines(text)
    anchor = first_index(lines, r"^(?:certificate\s+of\s+completion\s+for|has\s+successfully\s+satisfied\s+the\s+requirements\s+for)\s*:?\s*$")
    if anchor is None:
        return fields
    if anchor:
        name = lines[anchor - 1]
        if len(letters(name)) >= 3 and len(name.split()) <= 10 and not re.search(r"\d|https?://|\b(?:certificate|academy|issuer|requirements)\b", name, re.I):
            fields["name"] = name
    title = []
    for line in lines[anchor + 1:]:
        if re.match(r"^(?:course\s+hours|\d+\s+hours|issued\s+(?:on|by)|digital\s+badge|verify\b|https?://|certificate\s+verification\s+url|payload\b)", line, re.I) or MONTH_DATE.match(line):
            break
        if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", line):
            break
        title.append(line)
    if title:
        fields["course"] = " ".join(title)
    return fields


LAYOUT_PARSERS = {"coursera": parse_coursera, "udemy": parse_udemy, "nptel": parse_nptel, "credly": parse_credly}


def line_above(lines, anchor_pattern: str) -> Optional[str]:
    """The nearest line above the anchor line that overlaps it horizontally, i.e. in the same column; dates skipped."""
    anchor = next((line for line in lines if re.match(anchor_pattern, line[4].strip(), re.I)), None)
    if anchor is None:
        return None
    above = [line for line in lines
             if line[3] <= anchor[1] + 2 and line[0] < anchor[2] and line[2] > anchor[0]
             and line[4].strip() and not MONTH_DATE.match(line[4].strip())]
    return max(above, key=lambda line: line[3])[4].strip() if above else None


def parse_pdf_layout(platform: str, lines) -> Dict[str, str]:
    """
    Fields a PDF's line positions settle better than its text: on a Coursera certificate the holder's name is the
    line just above "has successfully completed", in the same column. An edited PDF may store the name last in its
    text, and text sorted by position mixes in the signer's column beside it.
    """
    if (platform or "").lower() != "coursera":
        name = line_above(lines, r"^has\s+successfully\s+achieved\s+(?:a\s+)?student\s+level\s+credential")
        if name and len(letters(name)) >= 4 and not re.search(r"\d|\b(?:certificate|director|academy)\b", name, re.I):
            return {"name": name}
        return {}
    name = line_above(lines, "^" + phrase("has successfully completed"))
    return {"name": name} if name else {}


def parse_layout(platform: str, text: str) -> Dict[str, str]:
    parser = LAYOUT_PARSERS.get((platform or "").lower())
    fields = parse_completion_statement(text)
    if parser:
        fields.update(parser(text))
    return fields


def parse_completion_statement(text: str) -> Dict[str, str]:
    """Recipient and wrapped title explicitly attached to a course-completion statement.

    Used across issuers: the claim is the title in the completion sentence, not a
    logo, skill list or miniature badge elsewhere on the certificate.
    """
    lines = text_lines(text)
    anchor = re.compile(r"\bhas\s+successfully\s+achieved\s+(?:a\s+)?student\s+level\s+credential\s+for\s+completing\s+(?:the\s+)?", re.I)
    for index, line in enumerate(lines):
        match = anchor.search(line)
        if not match:
            continue
        fields = {}
        candidate = line[:match.start()].strip() or (lines[index - 1] if index else "")
        if (4 <= len(letters(candidate)) and len(candidate.split()) <= 10
                and not re.search(r"\d|https?://|\b(?:certificate|director|instructor|academy|issued)\b", candidate, re.I)):
            fields["name"] = candidate
        remainder = " ".join([line[match.end():], *lines[index + 1:]])
        course = re.match(r"(.+?)\s+course\b(?=\s*(?:[.!](?:\s|$)|$|The\s+student\b|Issued\s+on\b|Director\b))", remainder, re.I)
        if course:
            fields["course"] = re.sub(r"\s+", " ", course.group(1)).strip(" \"'.:")
        return fields
    for index, line in enumerate(lines):
        completion = re.match(r"^for\s+(?:successfully\s+)?completing\s+(?:the\s+)?(?:Cisco\s+Networking\s+Academy[®\s]+)?(.+)$", line, re.I)
        if completion:
            title = re.sub(r"\s+course\.?$", "", completion.group(1), flags=re.I).strip()
            fields = {"course": title} if title else {}
            candidate = lines[index - 1] if index else ""
            if (len(letters(candidate)) >= 4 and len(candidate.split()) <= 10
                    and not re.search(r"\d|\b(?:certificate|director|instructor|academy)\b", candidate, re.I)):
                fields["name"] = candidate
            return fields
    return {}


def parse_infosys(text: str) -> Dict[str, str]:
    """Recipient/course spans between explicit certificate anchors, including wrapped titles."""
    fields = {}
    name = re.search(r'(?:certificate\s+is\s+awarded\s+to|presented\s+to)\s*[:\-]?\s*(.+?)(?=\s+for\s+(?:successfully|actively))', text, re.I | re.S)
    if name:
        fields['name'] = re.sub(r'\s+', ' ', name.group(1)).strip()
    course = re.search(r'for\s+(?:successfully\s+completing\s+(?:the\s+)?course|actively\s+participating\s+in|actively\s+participating\s+and\s+completing\s+the\s+mandatory\s+assignment\s+related\s+to)\s*[:\-]?\s*(.+?)(?=\s+(?:on\s+(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|August|September|October|November|December)|conducted\s+(?:on|from)|Issued\s+on|Infosys\s*\|))', text, re.I | re.S)
    if course:
        fields['course'] = re.sub(r'\s+', ' ', course.group(1)).strip()
    return fields

LAYOUT_PARSERS['infosys'] = parse_infosys
