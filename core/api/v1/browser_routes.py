"""Browser and authentication API routes."""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from browser.browser_manager import BrowserManager
from browser.session_manager import SessionManager
from browser.authentication import AuthenticationManager, AuthStatus

router = APIRouter(tags=["browser-auth"])

# Singleton managers for process lifetime
_browser_mgr = BrowserManager()
_session_mgr = SessionManager()
_auth_mgr: Optional[AuthenticationManager] = None


def get_authentication_manager() -> AuthenticationManager:
    global _auth_mgr
    if _auth_mgr is None:
        _auth_mgr = AuthenticationManager(_browser_mgr, _session_mgr)
    return _auth_mgr


class StartBrowserResponse(BaseModel):
    status: str
    running: bool
    url: str = ""
    title: str = ""


class AuthenticationResponse(BaseModel):
    status: str
    authenticated: bool
    url: str = ""
    message: str = ""


@router.get("/browser/status")
async def browser_status():
    return await _browser_mgr.get_browser_status()


@router.post("/browser/start", response_model=StartBrowserResponse)
async def start_browser():
    ok = await _browser_mgr.start_browser(
        persistent=True,
        user_data_dir=str(_session_mgr.profile_dir),
    )
    return StartBrowserResponse(
        status="running" if ok else "failed",
        running=ok,
        url=_browser_mgr.get_url(),
        title=await _browser_mgr.get_title(),
    )


@router.post("/browser/stop")
async def stop_browser():
    if _auth_mgr is not None:
        await _auth_mgr.stop()
    else:
        await _browser_mgr.close_browser()
    return {"status": "stopped"}


@router.post("/authentication/start", response_model=AuthenticationResponse)
async def start_authentication():
    mgr = get_authentication_manager()
    status = await mgr.start_authentication()
    message = (
        "Authenticated session detected."
        if status == AuthStatus.AUTHENTICATED
        else "Browser is open. Please complete login/Cloudflare verification manually in the visible browser window."
    )
    return AuthenticationResponse(
        status=status.value,
        authenticated=status == AuthStatus.AUTHENTICATED,
        url=mgr.current_url,
        message=message,
    )


@router.get("/authentication/status", response_model=AuthenticationResponse)
async def authentication_status():
    mgr = get_authentication_manager()
    status = await mgr.check_authentication()
    return AuthenticationResponse(
        status=status.value,
        authenticated=status == AuthStatus.AUTHENTICATED,
        url=mgr.current_url,
        message="",
    )


@router.post("/authentication/confirm", response_model=AuthenticationResponse)
async def confirm_authentication():
    mgr = get_authentication_manager()
    status = await mgr.confirm_authentication()
    return AuthenticationResponse(
        status=status.value,
        authenticated=status == AuthStatus.AUTHENTICATED,
        url=mgr.current_url,
        message="Authentication confirmed by user.",
    )
