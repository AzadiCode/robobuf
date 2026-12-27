"""AI Copilot: پیشنهاد تغییر، نمایش Added/Modified/Removed، تأیید کاربر و اعمال امن."""
import logging

import ai_planner
import db
import editor
from models import AIProposal, Project, utcnow
from node_schemas import ConfigError
from validator import validate

log = logging.getLogger("studio.copilot")


async def propose(owner_id, project, request, mode="build"):
    """تولید پیشنهاد تغییر (بدون اعمال روی پروژه)."""
    request = str(request or "").strip()
    if len(request) < 2:
        raise ConfigError("درخواست خود را بنویسید (مثلاً: رباتی بساز که سلام کند).")
    if len(request) > 3000:
        raise ConfigError("درخواست بیش از حد طولانی است.")
    mode = mode if mode in ("build", "modify", "explain", "fix") else "build"
    current = editor.normalize_workflow(db.loads(project.workflow, {}) or {})
    diagnostics = validate(current) if mode == "fix" else None
    plan = await ai_planner.plan(request, current, mode, diagnostics)
    operations = plan["operations"] if mode != "explain" else []
    if mode in ("build", "modify", "fix") and not operations and plan["questions"]:
        return {"proposal_id": None, "status": "needs_info", "message": plan["message"],
                "questions": plan["questions"], "diff": editor.diff_workflows(current, current),
                "warnings": [], "validation": {"errors": len(validate(current)["errors"]),
                                               "warnings": len(validate(current)["warnings"])}}
    new_wf, report = editor.apply_operations(current, operations) if operations else (current, {"warnings": []})
    diff = editor.diff_workflows(current, new_wf)
    new_diag = validate(new_wf)
    base_stamp = project.updated_at.isoformat() if project.updated_at else ""
    result = {"message": plan["message"], "questions": plan["questions"],
              "warnings": report.get("warnings", []),
              "diff": diff, "operations_count": len(operations),
              "validation": {"errors": len(new_diag["errors"]), "warnings": len(new_diag["warnings"]),
                             "messages": [e["message"] for e in new_diag["errors"][:5]]},
              "proposal_id": None, "status": "no_changes"}
    if diff["has_changes"]:
        session = db.Session()
        try:
            proposal = AIProposal(id=db.new_id(12), project_id=project.id, user_id=owner_id, mode=mode,
                                  request=request[:2000], message=plan["message"][:2000],
                                  questions=db.dumps(plan["questions"]), operations=db.dumps(operations),
                                  diff=db.dumps(diff), base_updated_at=base_stamp, status="pending",
                                  created_at=utcnow())
            session.add(proposal)
            session.commit()
            result["proposal_id"] = proposal.id
            result["status"] = "pending"
        finally:
            db.Session.remove()
        db.log_event(project.id, "info", f"پیشنهاد Copilot ساخته شد ({len(operations)} عملیات).")
    return result


def get_proposal(owner_id, proposal_id):
    session = db.Session()
    try:
        proposal = session.get(AIProposal, proposal_id)
        if not proposal:
            raise ConfigError("پیشنهاد پیدا نشد.")
        project = session.get(Project, proposal.project_id)
        if not project or project.owner_id != owner_id:
            raise ConfigError("به این پیشنهاد دسترسی ندارید.")
        return proposal
    finally:
        db.Session.remove()


def apply_proposal(owner_id, proposal_id):
    """اعمال پیشنهاد پس از تأیید کاربر؛ اگر پروژه تغییر کرده باشد رد می‌شود."""
    session = db.Session()
    try:
        proposal = session.get(AIProposal, proposal_id)
        if not proposal:
            raise ConfigError("پیشنهاد پیدا نشد.")
        project = session.get(Project, proposal.project_id)
        if not project or project.owner_id != owner_id:
            raise ConfigError("به این پیشنهاد دسترسی ندارید.")
        if proposal.status != "pending":
            raise ConfigError("این پیشنهاد قبلاً اعمال یا رد شده است.")
        stamp = project.updated_at.isoformat() if project.updated_at else ""
        if proposal.base_updated_at and stamp != proposal.base_updated_at:
            proposal.status = "stale"
            session.commit()
            raise ConfigError("پروژه بعد از این پیشنهاد تغییر کرده است. لطفاً دوباره درخواست بدهید.")
        current = editor.normalize_workflow(db.loads(project.workflow, {}) or {})
        operations = db.loads(proposal.operations, []) or []
        new_wf, report = editor.apply_operations(current, operations)
        diff = editor.diff_workflows(current, new_wf)
        project.workflow = db.dumps(new_wf)
        project.updated_at = utcnow()
        proposal.status = "applied"
        session.commit()
        db.log_event(project.id, "info", "تغییرات Copilot پس از تأیید کاربر اعمال شد.",
                     {"proposal": proposal_id, "operations": len(operations)})
        return {"workflow": new_wf, "diff": diff, "warnings": report.get("warnings", []),
                "message": proposal.message}
    finally:
        db.Session.remove()


def reject_proposal(owner_id, proposal_id):
    session = db.Session()
    try:
        proposal = session.get(AIProposal, proposal_id)
        if not proposal:
            raise ConfigError("پیشنهاد پیدا نشد.")
        project = session.get(Project, proposal.project_id)
        if not project or project.owner_id != owner_id:
            raise ConfigError("به این پیشنهاد دسترسی ندارید.")
        if proposal.status == "pending":
            proposal.status = "rejected"
            session.commit()
        return {"ok": True}
    finally:
        db.Session.remove()


def list_proposals(owner_id, project_id, limit=10):
    session = db.Session()
    try:
        project = session.get(Project, project_id)
        if not project or project.owner_id != owner_id:
            raise ConfigError("پروژه پیدا نشد.")
        rows = (session.query(AIProposal).filter(AIProposal.project_id == project_id)
                .order_by(AIProposal.created_at.desc()).limit(limit).all())
        return [{"id": r.id, "mode": r.mode, "status": r.status, "message": r.message,
                 "created_at": r.created_at.isoformat() if r.created_at else "",
                 "diff": db.loads(r.diff, {}) or {}} for r in rows]
    finally:
        db.Session.remove()
