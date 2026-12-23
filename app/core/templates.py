from fastapi.templating import Jinja2Templates

from app.core.config import APP_DIR
from app.services.tmdb import image_url

templates = Jinja2Templates(directory=APP_DIR / "templates")
templates.env.globals["tmdb_image_url"] = image_url
