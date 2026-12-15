"""ASIK is one national host (settings.ASIK_HOST), not a per-puskesmas field."""

import inspect

from app.config import settings
from app.schemas.puskesmas import PuskesmasCreate, PuskesmasDetailOut, PuskesmasOut, PuskesmasUpdate


def test_default_host_is_national_asik():
    assert settings.ASIK_HOST == "sehatindonesiaku.kemkes.go.id"


def test_puskesmas_schemas_have_no_asik_url():
    for model in (PuskesmasCreate, PuskesmasUpdate, PuskesmasOut, PuskesmasDetailOut):
        assert "asik_url" not in model.model_fields, model.__name__
    # A puskesmas is created without any ASIK domain.
    assert PuskesmasCreate(name="Puskesmas Uji").name == "Puskesmas Uji"


def test_asik_tasks_and_routes_read_the_setting_not_the_column():
    from app.api.routes import scrape as scrape_routes
    from app.api.routes import sync as sync_routes
    from app.tasks import create_patient, scrape, sync

    for mod in (create_patient, scrape, sync, scrape_routes, sync_routes):
        src = inspect.getsource(mod)
        assert "asik_url" not in src, mod.__name__
    for mod in (create_patient, scrape, sync, scrape_routes):
        assert "settings.ASIK_HOST" in inspect.getsource(mod), mod.__name__
