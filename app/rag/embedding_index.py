
import json
import logging
from pathlib import Path

from app.config import get_settings
from app.llm.client import LLMClient
from app.rag.course_loader import load_courses

log = logging.getLogger(__name__)

INDEX_PATH = Path(__file__).resolve().parent / "course_embeddings.json"


def course_to_document(course: dict) -> str:
    """Convert a course into text useful for semantic search."""

    return f"search_document: {course.get('title') or 'Unknown'}"


def build_embedding_index():
    courses = load_courses()

    if not courses:
        raise ValueError("No courses returned from Supabase.")

    documents = [
        course_to_document(course)
        for course in courses
    ]

    model = get_settings().embed_model
    embeddings = LLMClient(timeout=300).embed(documents, model=model)

    if len(embeddings) != len(courses):
        raise ValueError("Embedding count does not match course count.")

    index = {
        "model": model,
        "courses": courses,
        "embeddings": embeddings,
    }

    INDEX_PATH.write_text(
        json.dumps(index, ensure_ascii=False),
        encoding="utf-8",
    )

    log.info("Indexed %d courses (%d dimensions) to %s",
             len(courses), len(embeddings[0]), INDEX_PATH)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_embedding_index()
