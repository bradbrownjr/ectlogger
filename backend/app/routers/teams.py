"""Assemble the Teams API under /teams."""
from fastapi import APIRouter, Depends

from app.routers.teams_core import router as teams_core_router, seen_by_teammate
from app.routers.teams_custom_fields import router as teams_custom_fields_router
from app.routers.teams_members import router as teams_members_router
from app.routers.teams_exercises import router as teams_exercises_router
from app.routers.teams_export import router as teams_export_router
from app.routers.teams_applications import router as teams_applications_router
from app.routers.teams_cert_report import router as teams_cert_report_router
from app.routers.teams_claims import router as teams_claims_router
from app.routers.teams_history import router as teams_history_router
from app.routers.teams_imports import router as teams_imports_router
from app.routers.teams_library import router as teams_library_router
from app.routers.teams_attention import router as teams_attention_router
from app.routers.teams_assets import router as teams_assets_router
from app.routers.teams_custody import router as teams_custody_router
from app.routers.teams_guides import router as teams_guides_router
from app.routers.teams_sweeps import router as teams_sweeps_router
from app.routers.teams_maintenance import router as teams_maintenance_router
from app.routers.teams_ownership import router as teams_ownership_router
from app.routers.teams_stations import router as teams_stations_router
from app.routers.teams_saved_views import router as teams_saved_views_router
from app.routers.teams_equipment import router as teams_equipment_router
from app.routers.teams_issued_items import router as teams_issued_items_router
from app.routers.teams_agencies import router as teams_agencies_router
from app.routers.teams_binder import router as teams_binder_router
from app.routers.teams_county_sheets import router as teams_county_sheets_router
from app.routers.teams_post_offices import router as teams_post_offices_router
from app.routers.teams_section_capabilities import router as teams_section_capabilities_router
from app.routers.teams_section_meetings import router as teams_section_meetings_router
from app.routers.teams_section_nets import router as teams_section_nets_router
from app.routers.teams_announcements import router as teams_announcements_router
from app.routers.teams_incidents import router as teams_incidents_router
from app.routers.teams_section_report import router as teams_section_report_router
from app.routers.teams_section_calendar import router as teams_section_calendar_router
from app.routers.teams_locations import router as teams_locations_router
from app.routers.teams_radio_plans import router as teams_radio_plans_router
from app.routers.teams_callouts import router as teams_callouts_router
from app.routers.teams_handover import router as teams_handover_router
from app.routers.teams_open_actions import router as teams_open_actions_router
from app.routers.teams_training import router as teams_training_router
from app.routers.teams_planned import router as teams_planned_router
from app.routers.teams_tag_boards import router as teams_tag_boards_router
from app.routers.teams_tag_devices import router as teams_tag_devices_router
from app.routers.teams_tag_exports import router as teams_tag_exports_router
from app.routers.teams_coverage import router as teams_coverage_router
from app.routers.teams_hours import router as teams_hours_router
from app.routers.teams_admin_requests import router as teams_admin_requests_router
from app.routers.teams_monthly_report import router as teams_monthly_report_router
from app.routers.teams_setup import router as teams_setup_router
from app.routers.teams_texting import router as teams_texting_router

router = APIRouter(tags=["teams"], dependencies=[Depends(seen_by_teammate)])
router.include_router(teams_claims_router, prefix="/teams")
# Their /teams/nets-due and /teams/announcements-now come before /teams/{team_id}.
router.include_router(teams_announcements_router, prefix="/teams")
router.include_router(teams_incidents_router, prefix="/teams")
router.include_router(teams_section_nets_router, prefix="/teams")
# Before teams_core, so /teams/admin-requests is never read as a team id.
router.include_router(teams_admin_requests_router, prefix="/teams")
# Before teams_core, so /teams/library/references is never read as a team id.
router.include_router(teams_library_router, prefix="/teams")
router.include_router(teams_core_router, prefix="/teams")
router.include_router(teams_members_router, prefix="/teams")
router.include_router(teams_custom_fields_router, prefix="/teams")
router.include_router(teams_stations_router, prefix="/teams")
router.include_router(teams_saved_views_router, prefix="/teams")
router.include_router(teams_equipment_router, prefix="/teams")
router.include_router(teams_issued_items_router, prefix="/teams")
router.include_router(teams_export_router, prefix="/teams")
router.include_router(teams_applications_router, prefix="/teams")
router.include_router(teams_history_router, prefix="/teams")
router.include_router(teams_imports_router, prefix="/teams")
router.include_router(teams_assets_router, prefix="/teams")
router.include_router(teams_custody_router, prefix="/teams")
router.include_router(teams_guides_router, prefix="/teams")
router.include_router(teams_sweeps_router, prefix="/teams")
router.include_router(teams_maintenance_router, prefix="/teams")
router.include_router(teams_ownership_router, prefix="/teams")
router.include_router(teams_agencies_router, prefix="/teams")
router.include_router(teams_binder_router, prefix="/teams")
router.include_router(teams_county_sheets_router, prefix="/teams")
router.include_router(teams_post_offices_router, prefix="/teams")
router.include_router(teams_section_capabilities_router, prefix="/teams")
router.include_router(teams_section_meetings_router, prefix="/teams")
router.include_router(teams_section_report_router, prefix="/teams")
router.include_router(teams_section_calendar_router, prefix="/teams")
router.include_router(teams_locations_router, prefix="/teams")
router.include_router(teams_radio_plans_router, prefix="/teams")
router.include_router(teams_callouts_router, prefix="/teams")
router.include_router(teams_open_actions_router, prefix="/teams")
router.include_router(teams_handover_router, prefix="/teams")
router.include_router(teams_training_router, prefix="/teams")
router.include_router(teams_attention_router, prefix="/teams")
# Before the boards, so /tag-boards/sheet-options is never read as a board id.
router.include_router(teams_tag_exports_router, prefix="/teams")
router.include_router(teams_tag_boards_router, prefix="/teams")
router.include_router(teams_planned_router, prefix="/teams")
router.include_router(teams_tag_devices_router, prefix="/teams")
router.include_router(teams_coverage_router, prefix="/teams")
router.include_router(teams_exercises_router, prefix="/teams")
router.include_router(teams_hours_router, prefix="/teams")
router.include_router(teams_texting_router, prefix="/teams")
router.include_router(teams_monthly_report_router, prefix="/teams")
router.include_router(teams_cert_report_router, prefix="/teams")
router.include_router(teams_setup_router, prefix="/teams")
