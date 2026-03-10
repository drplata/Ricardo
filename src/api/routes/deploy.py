"""Pull-based deploy webhook — CI triggers this over HTTPS instead of SSH."""

import hmac
import logging
import subprocess

from fastapi import APIRouter, Header, HTTPException

from src.config.settings import config

logger = logging.getLogger(__name__)
router = APIRouter()

DEPLOY_SCRIPT = "/var/www/robo-advisor/scripts/deploy.sh"


@router.post("/deploy/webhook")
async def trigger_deploy(x_deploy_token: str = Header(...)):
    """Trigger a production deploy via the local deploy script.

    Called by GitHub Actions after all CI checks pass.  The script runs
    detached from this process so the API can restart itself mid-deploy.
    """
    if not config.DEPLOY_WEBHOOK_TOKEN:
        raise HTTPException(status_code=503, detail="Deploy webhook not configured")

    if not hmac.compare_digest(x_deploy_token, config.DEPLOY_WEBHOOK_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid deploy token")

    logger.info("Deploy webhook triggered — spawning deploy script")

    # Use systemd-run to launch in its own cgroup scope so the script
    # survives when systemctl restart kills the API's cgroup.
    subprocess.Popen(
        [
            "systemd-run",
            "--scope",
            "--unit=strategy-investor-deploy",
            "bash",
            DEPLOY_SCRIPT,
        ],
        stdout=open("/var/log/strategy-investor-deploy.log", "a"),  # noqa: SIM115
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    return {
        "status": "deploy_started",
        "message": "Deploy script spawned — check /var/log/strategy-investor-deploy.log",
    }
