"""Append-only review decisions and the exact downstream release set."""

from collections import defaultdict

from sqlalchemy import select

from app.workflow.models import DrawingFileDecision


def decision_history(db, revision_ids):
    result = defaultdict(lambda: defaultdict(list))
    if revision_ids:
        for row in db.scalars(
            select(DrawingFileDecision)
            .where(DrawingFileDecision.revision_id.in_(revision_ids))
            .order_by(DrawingFileDecision.order_version)
        ):
            result[row.revision_id][row.file_id].append(row)
    return result


def approved_file_ids(revision, file_ids, history):
    if not revision.submitted_at or revision.decision != "Approved":
        return set()
    if not history:
        # Previous versions approved a complete package. Keep its original meaning.
        return set(file_ids)
    return {
        file_id
        for file_id in file_ids
        if history.get(file_id) and history[file_id][-1].decision == "Approved"
    }
