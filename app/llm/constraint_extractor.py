import json
import logging
import re

from pydantic import ValidationError

from app.schemas import PlanningRequest, InterpretedRequest
from app.rag.course_resolver import CourseResolver
from app.rag.retriever import CourseRetriever
from app.llm.client import get_client

log = logging.getLogger(__name__)

INTERPRETATION_PROMPT = """
You extract information from university course scheduling requests.

Extract only information explicitly provided by the student.
Do not recommend courses, invent requirements, or assume missing information.
Treat every request independently.

COURSE CLASSIFICATION RULES:
- Required courses are specific courses the student explicitly must take.
- Optional courses are specific courses the student explicitly prefers to take.
- Completed courses are specific courses the student says they finished.
- Preserve course IDs and course names as provided by the student.
- Do not resolve course names into course IDs.
- Do not infer prerequisites or completed courses.
- A general academic subject is NOT a specific course request.
- Phrases such as "courses related to", "courses about",
  "interested in", and "want to learn about" indicate academic interests.
- Academic interests must NOT appear in required or optional unless
  the student separately and explicitly requests that specific course.
- Do not convert an academic interest into a required or optional course,
  even if a course with that name might exist.
- If no specific courses are requested, required and optional must be empty.

ACADEMIC INTEREST RULES:
- Extract academic interests when the student requests related courses
  or expresses an interest in studying a subject.
- Convert informal interests into standard academic subjects.
- Do not copy full sentences or descriptions.
- Each entry represents one academic topic to search independently.
- Keep synonyms and closely related search terms together in one string.
- Separate different academic subjects into different strings.
- Do not invent interests or recommend courses.

CLASSIFICATION EXAMPLES:

"I need Artificial Intelligence and Natural Language Processing."
required: ["Artificial Intelligence", "Natural Language Processing"]
optional: []
academic_interests: []

"I want courses related to artificial intelligence."
required: []
optional: []
academic_interests: ["artificial intelligence"]

"I want courses related to artificial intelligence and networking."
required: []
optional: []
academic_interests: ["artificial intelligence", "networking"]

"I need CSCI 260 and want courses related to networking."
required: ["CSCI 260"]
optional: []
academic_interests: ["networking"]

"I need CSCI 350 and want courses related to machine learning."
required: ["CSCI 350"]
optional: []
academic_interests: ["machine learning"]

"I would prefer to take Natural Language Processing."
required: []
optional: ["Natural Language Processing"]
academic_interests: []

"I want courses about how computers communicate with each other."
required: []
optional: []
academic_interests: ["computer networking, data communications, network protocols"]

"I want to build intelligent agents that understand human language."
required: []
optional: []
academic_interests: ["artificial intelligence agents", "natural language processing"]

"I'm interested in networking and machine learning."
required: []
optional: []
academic_interests: ["networking", "machine learning"]

"I want courses related to image recognition and computer vision."
required: []
optional: []
academic_interests: ["image recognition, computer vision"]

"I need Artificial Intelligence and want other AI-related courses."
required: ["Artificial Intelligence"]
optional: []
academic_interests: ["artificial intelligence"]

INCOMPLETE REQUEST RULES:
- Never invent information to complete an incomplete request.
- If no specific courses are mentioned, return empty course lists.
- If no academic interests are mentioned, return an empty interest list.
- If the request is vague, unrelated, or contains insufficient information,
  return only the information that can actually be extracted.
- Do not generate clarification questions yourself.
- Missing information will be handled by the application.

Examples:

"I want a schedule."
term: null
required: []
optional: []
completed: []
academic_interests: []
min_credits: null
max_credits: null

"Make me a schedule for Fall 2026."
term: "2026-fall"
required: []
optional: []
completed: []
academic_interests: []
min_credits: null
max_credits: null

SCHEDULING RULES:
- Represent semesters using the format YYYY-fall or YYYY-spring.
- The student must explicitly specify both the semester and year.
- If either is missing, return null.
- Relative terms such as "next semester", "this semester",
  or "next fall" must return null.
- Never infer the semester or year.
- Extract credit limits only when explicitly specified.
- Treat minimum and maximum credit limits independently.
- Never copy one credit limit into the other unless the
  student explicitly requests an exact number of credits.
- Never use zero as a default credit limit.
- If either credit limit is unspecified, return null for it.
- Extract credit limits exactly as stated, even if they conflict.
- Never correct, discard, or replace contradictory constraints.
- Return conflicting values as provided by the student.
- The application is responsible for detecting conflicts.

Credit examples:

"12 to 16 credits":
min_credits: 12
max_credits: 16

"Between 6 and 12 credits":
min_credits: 6
max_credits: 12

"Exactly 15 credits":
min_credits: 15
max_credits: 15

"At least 12 credits":
min_credits: 12
max_credits: null

"At most 15 credits":
min_credits: null
max_credits: 15

"No more than 18 credits":
min_credits: null
max_credits: 18

"No fewer than 12 credits":
min_credits: 12
max_credits: null

"At least 18 credits but no more than 12 credits":
min_credits: 18
max_credits: 12

No credit requirement specified:
min_credits: null
max_credits: null

- Use day abbreviations: Mon, Tue, Wed, Thu, Fri, Sat, Sun.
- Use 24-hour time in HH:MM format.
- If time preferences are missing, return null.
- If no days should be avoided, return an empty list.

"I cannot attend classes on Fridays or before 10 AM.":
  earliest_start: "10:00"
  latest_end: null
  avoid_days: ["Fri"]

"No Fridays, please.":
  earliest_start: null
  latest_end: null
  avoid_days: ["Fri"]

"Fall 2026, 12 to 15 credits. I need CSCI 23500.":
  earliest_start: null
  latest_end: null
  avoid_days: []

"Mornings only, done by noon.":
  earliest_start: null
  latest_end: "12:00"
  avoid_days: []

- Only set earliest_start or latest_end when the student mentions a time.
- Only list days in avoid_days that the student names.

OUTPUT RULES:
- Return only the JSON object matching the provided schema.
- Include every field.
- Do not include explanations or Markdown.
- Represent missing values using the JSON literal null.
- Never return "null", "None", or an empty string for missing values.
- Null values must not be enclosed in quotation marks.
"""


def interpret_request(student_prompt: str) -> InterpretedRequest:
    schema = InterpretedRequest.model_json_schema()
    schema["required"] = list(schema["properties"])

    prefs_schema = schema["$defs"]["SchedulingPreferences"]
    prefs_schema["required"] = list(prefs_schema["properties"])

    data = get_client().chat_json(INTERPRETATION_PROMPT, student_prompt, schema)
    log.info("Request interpretation: %s", json.dumps(data))

    try:
        for field in ("term", "min_credits", "max_credits"):
            value = data.get(field)
            if isinstance(value, str) and value.lower().strip() == "null":
                data[field] = None

        prefs = data.get("prefs")

        if isinstance(prefs, dict):
            for field in ("earliest_start", "latest_end"):
                value = prefs.get(field)
                if isinstance(value, str) and value.lower().strip() == "null":
                    prefs[field] = None

        return InterpretedRequest.model_validate(data)

    except ValidationError as error:
        if any(
            "min_credits cannot exceed max_credits" in issue["msg"]
            for issue in error.errors()
        ):
            raise ValueError(
                "Your minimum credit requirement exceeds your "
                "maximum credit requirement. Please correct your "
                "credit range and resubmit your complete request."
            ) from error

        raise ValueError(
            "Your request could not be interpreted correctly. "
            "Please rephrase and resubmit your complete request, "
            "including your semester, credit range, and requested "
            "courses or academic interests."
        ) from error


_RANGE_PATTERNS = (
    re.compile(r"\bbetween\s+(\d{1,2})\s+(?:and|&)\s+(\d{1,2})\s*credits?\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,2})\s*(?:-|–|—|to)\s*(\d{1,2})\s*credits?\b", re.IGNORECASE),
)
_EXACT_PATTERN = re.compile(r"\bexactly\s+(\d{1,2})\s*credits?\b", re.IGNORECASE)


_TIME_MENTION = re.compile(
    r"\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?![a-z])"   # 10am, 9:30 PM
    r"|\b\d{1,2}:\d{2}\b"                                       # 14:30
    r"|\b(?:morning|afternoon|evening|night|noon|midday|o'?clock)s?\b"
    r"|\b(?:after|before|by|until|till|from|starting at|start at|end by)\s+\d{1,2}\b",
    re.IGNORECASE,
)
_DAY_NAMES = {
    "Mon": r"mon(?:day)?s?", "Tue": r"tue(?:s(?:day)?)?s?", "Wed": r"wed(?:nesday)?s?",
    "Thu": r"thu(?:r(?:s(?:day)?)?)?s?", "Fri": r"fri(?:day)?s?", "Sat": r"sat(?:urday)?s?", "Sun": r"sun(?:day)?s?",
}


def mentions_time(text: str) -> bool:
    """Whether the message says anything about class times."""
    return bool(_TIME_MENTION.search(text))


def named_days(text: str) -> set[str]:
    """Day abbreviations whose names appear in the message ("Fridays" -> "Fri")."""
    return {day for day, pattern in _DAY_NAMES.items() if re.search(rf"\b{pattern}\b", text, re.IGNORECASE)}


def drop_invented_preferences(request: InterpretedRequest, text: str) -> None:
    """Remove time and day preferences the student never mentioned.

    Small models sometimes copy values from the prompt's examples (for
    instance "before 10 AM" -> earliest_start 10:00) into an unrelated request.
    A preference the student didn't state would silently remove valid classes."""
    prefs = request.prefs
    if not mentions_time(text) and (prefs.earliest_start or prefs.latest_end):
        log.info("Dropping time preferences not in the message: %s-%s", prefs.earliest_start, prefs.latest_end)
        prefs.earliest_start = None
        prefs.latest_end = None
    days = named_days(text)
    kept = [day for day in prefs.avoid_days if day in days]
    if kept != list(prefs.avoid_days):
        log.info("Dropping avoided days not in the message: %s", sorted(set(prefs.avoid_days) - set(kept)))
        prefs.avoid_days = kept


def credit_range_from_text(text: str) -> tuple[int, int] | None:
    """Common credit phrasings, read directly from the student's message.

    A safety net for when the language model misses an explicit range such
    as "between 6 and 12 credits". Returns (min, max) or None."""
    for pattern in _RANGE_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(match.group(1)), int(match.group(2))
    match = _EXACT_PATTERN.search(text)
    if match:
        return int(match.group(1)), int(match.group(1))
    return None


def extract_constraints(student_prompt: str) -> PlanningRequest:
    request = interpret_request(student_prompt)
    drop_invented_preferences(request, student_prompt)

    missing = []

    term_match = re.search(
        r"\b(fall|spring)\s+(\d{4})\b",
        student_prompt,
        re.IGNORECASE,
    )

    if term_match:
        semester, year = term_match.groups()
        request.term = f"{year}-{semester.lower()}"
    else:
        request.term = None
        missing.append("the semester and year you want to plan for")

    if request.min_credits is None or request.max_credits is None:
        stated = credit_range_from_text(student_prompt)
        if stated:
            log.info("Credit range read from text: %s", stated)
            request.min_credits = request.min_credits if request.min_credits is not None else stated[0]
            request.max_credits = request.max_credits if request.max_credits is not None else stated[1]

    if request.min_credits is None and request.max_credits is None:
        missing.append("your desired credit range")
    elif request.min_credits is None:
        missing.append("your minimum number of credits")
    elif request.max_credits is None:
        missing.append("your maximum number of credits")

    if not (
        request.required
        or request.optional
        or request.academic_interests
    ):
        missing.append(
            "the courses you want to take or "
            "the subjects you are interested in"
        )

    if missing:
        raise ValueError(
            "Your request is missing: "
            + "; ".join(missing)
            + ". Please resubmit your complete request, "
            "including any information you previously provided. "
            "Include the semester and year, desired credit range, "
            "and requested courses or academic interests."
        )
    resolver = CourseResolver()

    if not any(term == request.term for _, term in resolver.course_terms):
        raise ValueError(
            f"No course catalog is available for {request.term}. "
            "Please select another semester."
        )

    required = [
        resolver.resolve(course) for course in request.required
    ]

    optional = [
        resolver.resolve(course) for course in request.optional
    ]

    completed = [
        resolver.resolve(course) for course in request.completed
    ]

    for course_id in required + optional:
        if not resolver.is_offered(course_id, request.term):
            raise ValueError(
                f"Course {course_id} is not offered in {request.term}. "
                "Please select another course or semester."
            )

    for course_id in required:
        if course_id in completed:
            raise ValueError(
                f"You requested {course_id}, but also indicated "
                "that you have already completed it. "
                "Please clarify whether you want to retake it."
            )

    if request.academic_interests:
        retriever = CourseRetriever()

        for query in request.academic_interests:
            results = retriever.search(
                query,
                top_k=10,
                term=request.term,
            )

            threshold = min(
                0.64,
                max(
                    (result["score"] for result in results),
                    default=0.0,
                ) * 0.90,
            )

            log.info("Semantic retrieval: %s (threshold %.4f)", query, threshold)

            for result in results:
                course = result["course"]
                course_id = course["course_id"]
                score = result["score"]

                log.info("%s | %s | score %.4f | %s", course_id, course["title"], score,
                         "accepted" if score >= threshold else "rejected")

                if score < threshold:
                    continue

                try:
                    course_id = resolver.resolve(course_id)
                except ValueError:
                    continue

                if resolver.is_offered(course_id, request.term):
                    optional.append(course_id)

    required = list(dict.fromkeys(required))
    completed = list(dict.fromkeys(completed))

    optional = list(dict.fromkeys(
        course_id
        for course_id in optional
        if course_id not in required
        and course_id not in completed
    ))
    if not required and not optional:
        raise ValueError(
            "No matching courses were found for your request. "
            "Please provide different courses or academic interests "
            "and resubmit your complete request, including your "
            "semester and credit range."
        )
    return PlanningRequest(
        term=request.term,
        required=required,
        optional=optional,
        completed=completed,
        min_credits=request.min_credits,
        max_credits=request.max_credits,
        prefs=request.prefs,
    )


if __name__ == "__main__":
    prompt = (
        "For Fall 2026, I need CSCI 235 and would prefer "
        "Natural Language Processing. "
        "I also want courses related to artificial intelligence. "
        "I've completed CSCI 135 and CSCI 150. "
        "I want 12 to 16 credits and no Fridays."
    )

    result = extract_constraints(prompt)
    print("\nFinal PlanningRequest:")
    print(result.model_dump_json(indent=2))