"""Find review-only condition and exception candidates within one version."""
import re
from collections import defaultdict

from evidence import ACTION_TERMS, explicit_actors


QUALIFIER_MARKER = re.compile(
    r"다만|예외|면제|제외(?:한다|된다)|경우|(?:완료|확인|접수|성립)되면|(?:한|된|있을|없을)\s+때(?:에만|에는)"
    r"|에도\s*불구하고|에\s*한하여|에만\s*적용"
    r"|(?<![가-힣])[가-힣]{1,40}\s+시(?:에만|에는|에|만)?(?=\s|[,.;]|$)"
)
ARTICLE = r"제\s*(\d{1,4})\s*조(?:\s*의\s*(\d{1,3}))?"
HEADING = re.compile(r"^\s*" + ARTICLE + r"(?=\s|[(:：.（]|$)")
MENTION = re.compile(ARTICLE + r"(?!\s*의\s*\d)")
HEADING_TITLE = re.compile(r"^\s*[（(]([^()（）\n]{2,70})[）)]")
PLAIN_TITLE = re.compile(r"^\s*[:：.]?\s*([^,.;!?。！？\n]{2,40})\s*$")
STANDALONE_TITLE = re.compile(r"^\s*[【〔]([^】〕\n]{2,70})[】〕]\s*$")
TITLE_MENTION = re.compile(
    r"""[‘“「『"']([^’”」』"'\r\n]{2,70})[’”」』"']\s*(?:조항\s*)?"""
    r"(?:에\s*(?:따라|따르|따른|의하|의한|해당|정한)|에서\s*(?:정|규정)|에도\s*불구하고|[을를]\s*(?:따르|따른|적용|참조))"
)
TOPIC_PARTICLE = re.compile(r"(?:으로부터|에서는|에게는|으로|에서|에게|에는|부터|까지|의|은|는|이|가|을|를|에|와|과)$")
TOPIC_ENDING = re.compile(r"(?:하여야한다|해야한다|하여야|해야|하도록|한다|하는|하며|하고|하지|하여|하되|할)$")
TOPIC_GENERIC = set("""
다만 예외 면제 경우 대상 의무 이행 조건 적용 관련 확인 완료 문서 계약 일정 기한 별도
당사자 담당자 책임자 관리자 원문 조항 규정 다음 아래 상기 해당 본다 따른다 정한다
있는 없는 한다 된다 있다 없다 받은 대한 위한 따라 통해 또는 그리고 그러므로 이내
""".split())


def topic_terms(body, actors):
    terms = set()
    for token in re.findall(r"[가-힣A-Za-z]{2,}", body):
        term = TOPIC_ENDING.sub("", TOPIC_PARTICLE.sub("", token))
        if len(term) >= 2 and term not in TOPIC_GENERIC and not any(term in actor for actor in actors):
            terms.add(ACTION_TERMS.get(term.casefold(), term.casefold()))
    return terms


def title_key(title):
    return " ".join(title.split())


def article_label(key):
    number, subnumber = key
    return f"제{number}조" + (f"의{subnumber}" if subnumber else "")


class ClauseLinks:
    def __init__(self, blocks):
        ordered = sorted(blocks, key=lambda block: (
            block["page"] or 0,
            block["box"][1] if block["box"] else float("inf"),
            block["id"],
        ))
        self.blocks = {block["id"]: block for block in ordered}
        self.sections = {}
        self.by_section = defaultdict(list)
        self.incoming = defaultdict(list)
        self.mentions = {}
        self.labels = {}
        bodies = {}
        current = None
        counts = defaultdict(int)
        titles = defaultdict(list)
        named_mentions = {}
        for block in ordered:
            identifier = block["id"]
            body = block["text"]
            heading = HEADING.match(body)
            if heading:
                current = heading.groups()
                counts[current] += 1
                self.labels[current] = article_label(current)
                body = body[heading.end():]
                if title := HEADING_TITLE.match(body):
                    titles[title_key(title[1])].append(current)
                    body = body[title.end():]
                elif (title := PLAIN_TITLE.fullmatch(body)) and 2 <= len(title[1].split()) <= 5:
                    label = title_key(title[1])
                    if not label.endswith(("한다", "된다", "있다", "없다", "이다", "따른다")):
                        titles[label].append(current)
                        body = ""
            elif title := STANDALONE_TITLE.fullmatch(body):
                label = title_key(title[1])
                current = (label, "title")
                counts[current] += 1
                titles[label].append(current)
                self.labels[current] = f"「{label}」"
                body = ""
            bodies[identifier] = body
            self.sections[identifier] = current
            self.mentions[identifier] = {match.groups() for match in MENTION.finditer(body)}
            named_mentions[identifier] = {title_key(match[1]) for match in TITLE_MENTION.finditer(body)}
            if QUALIFIER_MARKER.search(block["text"]):
                self.by_section[current].append(identifier)
        self.known = {key for key, count in counts.items() if count == 1}
        self.title_sections = {label: tuple(sections) for label, sections in titles.items()}
        self.named_mentions = named_mentions
        unique_titles = {label: sections[0] for label, sections in titles.items()
                         if len(sections) == 1 and sections[0] in self.known}
        ambiguous_titles = {label for label, sections in titles.items()
                            if label not in unique_titles and any(self.by_section[key] for key in sections)}
        self.title_conflicts = {label: {identifier for key in titles[label] for identifier in self.by_section[key]}
                                for label in ambiguous_titles}
        self.ambiguous = {identifier: names & ambiguous_titles for identifier, names in named_mentions.items()}
        for identifier, names in named_mentions.items():
            self.mentions[identifier].update(unique_titles[name] for name in names if name in unique_titles)
            if QUALIFIER_MARKER.search(self.blocks[identifier]["text"]):
                for key in self.mentions[identifier]:
                    self.incoming[key].append(identifier)
        self.order = list(self.blocks)
        self.positions = {identifier: index for index, identifier in enumerate(self.order)}
        self.actors = {identifier: explicit_actors(body) for identifier, body in bodies.items()}
        self.topics = {identifier: topic_terms(body, self.actors[identifier])
                       for identifier, body in bodies.items()}
        self.qualifiers = {identifier for identifier, body in bodies.items() if QUALIFIER_MARKER.search(body)}
        self.by_topic = defaultdict(set)
        for identifier in self.qualifiers:
            for term in self.topics[identifier]:
                self.by_topic[term].add(identifier)

    def ambiguous_titles(self, references):
        return sorted({name for ref in references for name in self.ambiguous.get(ref["id"], ())})[:6]

    def candidates(self, references, *, limit=12):
        included = {ref["id"] for ref in references}
        suggestions = {}
        for identifier in sorted(included):
            source = self.sections.get(identifier)
            for target in sorted(self.mentions.get(identifier, set()) & self.known, key=self.labels.__getitem__):
                if target != source:
                    for related in self.by_section[target]:
                        suggestions.setdefault(related, {"kind": "reference",
                            "reason": f"문단 {identifier}에서 {self.labels[target]} 참조"})
            if source in self.known:
                for related in self.incoming[source]:
                    if self.sections[related] != source:
                        suggestions.setdefault(related, {"kind": "reference",
                            "reason": f"{self.labels[source]} 참조 · 조건·예외 표현"})
        for identifier in sorted(included & self.blocks.keys()):
            source = self.sections[identifier]
            if (source is not None and source not in self.known) or self.ambiguous.get(identifier):
                continue
            position = self.positions[identifier]
            neighbors = {self.order[index] for index in (position - 1, position + 1)
                         if 0 <= index < len(self.order)}
            related_ids = neighbors & self.qualifiers
            after_note = position + 2
            if after_note < len(self.order):
                note, following = self.order[position+1:after_note+1]
                if self.sections[note] == source == self.sections[following] and not self.actors[note]:
                    if following in self.qualifiers and len(self.topics[identifier] & self.topics[following]) >= 2:
                        related_ids.add(following)
            actors = self.actors[identifier]
            if len(actors) == 1:
                for term in self.topics[identifier]:
                    related_ids.update(self.by_topic.get(term, ()))
            for related in related_ids - included - suggestions.keys():
                target = self.sections[related]
                if ((target is not None and target not in self.known)
                        or self.ambiguous.get(related)
                        or (self.mentions[related] and source not in self.mentions[related])):
                    continue
                other_actors = self.actors[related]
                if len(actors) > 1 or len(other_actors) > 1 or (actors and other_actors and actors != other_actors):
                    continue
                if related in neighbors and source == target:
                    suggestions[related] = {"kind": "adjacent",
                        "reason": f"명시적 참조 없음 · 문단 {identifier}의 인접 문단 · 조건·예외 표현"}
                elif self.positions[related] == after_note and source == target and not other_actors:
                    suggestions[related] = {"kind": "adjacent",
                        "reason": f"명시적 참조 없음 · 문단 {identifier} 뒤의 공통 업무 표현 · 주체 확인 필요"}
                elif actors and actors == other_actors and len(shared := self.topics[identifier] & self.topics[related]) >= 2:
                    suggestions[related] = {"kind": "topic", "reason":
                        "명시적 참조 없음 · 같은 당사자(" + ", ".join(sorted(actors)) + ")와 표현("
                        + ", ".join(sorted(shared)[:4]) + ") · 원문 대조 필요"}
        ordered = sorted(suggestions.keys() - included, key=lambda identifier: (
            {"reference": 0, "adjacent": 1, "topic": 2}[suggestions[identifier]["kind"]], self.positions[identifier]))
        return [{"id": identifier, "page": self.blocks[identifier]["page"], **suggestions[identifier]}
                for identifier in ordered[:limit]]
