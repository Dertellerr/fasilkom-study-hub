import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from backend.config import Settings, get_settings
from backend.schemas import (
    AuthConfig,
    AuthState,
    LoginResult,
    LogoutResult,
    MockLoginRequest,
    SsoLoginRequest,
    UserOut,
)
from backend.services import cas
from backend.services.mock_users import InvalidUsernameError, build_mock_user
from backend.services.return_to import safe_return_to
from backend.services.sessions import (
    create_cas_state_token,
    create_session_token,
    read_cas_state_token,
    read_session_token,
)

logger = logging.getLogger("stucil.auth")
router = APIRouter()

CAS_STATE_COOKIE = "stucil_cas_state"
CAS_STATE_PATH = "/api/auth/cas"


def _to_user_out(user: object) -> UserOut:
    return UserOut(**user.public_dict())  # type: ignore[attr-defined]


def _current_user(request: Request, settings: Settings):
    token = request.cookies.get(settings.cookie_name)
    return read_session_token(token, settings)


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
    )


def _set_cas_state_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=CAS_STATE_COOKIE,
        value=token,
        max_age=10 * 60,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
        path=CAS_STATE_PATH,
    )


def _clear_cas_state_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=CAS_STATE_COOKIE,
        path=CAS_STATE_PATH,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
    )


def _login_error(code: str, *, popup: bool = False) -> RedirectResponse:
    if popup:
        query = urlencode({"ok": "0", "error": code})
        return RedirectResponse(
            url=f"/login/sso-complete?{query}",
            status_code=303,
        )

    return RedirectResponse(url=f"/login?error={code}", status_code=303)


@router.get("/config", response_model=AuthConfig)
def auth_config(settings: Settings = Depends(get_settings)) -> AuthConfig:
    return AuthConfig(
        mode=settings.auth_mode,
        mock_enabled=settings.auth_mode == "mock" and not settings.is_production,
        cas_enabled=settings.auth_mode == "cas",
    )


@router.get("/me", response_model=AuthState)
def me(request: Request, settings: Settings = Depends(get_settings)) -> AuthState:
    user = _current_user(request, settings)
    return AuthState(
        authenticated=user is not None,
        user=_to_user_out(user) if user else None,
        mode=settings.auth_mode,
    )


@router.post("/mock/login", response_model=LoginResult)
def mock_login(
    payload: MockLoginRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LoginResult:
    if settings.auth_mode != "mock" or settings.is_production:
        raise HTTPException(
            status_code=403,
            detail="Mode mock tidak aktif. Gunakan login SSO UI.",
        )

    try:
        user = build_mock_user(payload.username)
    except InvalidUsernameError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Password hanya divalidasi tidak kosong oleh skema; tidak pernah disimpan.
    token = create_session_token(user, settings)
    _set_session_cookie(response, token, settings)

    return LoginResult(
        user=_to_user_out(user),
        return_to=safe_return_to(payload.return_to),
    )


@router.post("/sso/login", response_model=LoginResult)
async def sso_login(
    payload: SsoLoginRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LoginResult:
    """Login langsung ke CAS tanpa meninggalkan halaman STucil."""

    if settings.auth_mode != "cas":
        raise HTTPException(
            status_code=403,
            detail={
                "code": "sso_disabled",
                "message": "Login SSO tidak aktif di server.",
            },
        )

    password = payload.password.get_secret_value()

    try:
        user = await cas.login_with_password(
            settings,
            payload.username,
            password,
        )
    except cas.CASInvalidCredentialsError:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "sso_invalid_credentials",
                "message": "Username atau password SSO UI salah.",
            },
        ) from None
    except cas.CASBrowserRequiredError:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "sso_browser_required",
                "message": (
                    "SSO UI meminta verifikasi tambahan. "
                    "Coba login lewat jendela SSO."
                ),
            },
        ) from None
    except cas.CASUnavailableError:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "sso_unavailable",
                "message": "Server SSO UI tidak dapat dihubungi. Coba lagi.",
            },
        ) from None
    except cas.CASError:
        raise HTTPException(
            status_code=502,
            detail={
                "code": "sso_failed",
                "message": (
                    "Login SSO gagal diproses. "
                    "Coba lagi atau gunakan jendela SSO."
                ),
            },
        ) from None
    finally:
        # Password hanya hidup selama pemanggilan CAS di atas.
        password = ""

    token = create_session_token(user, settings)
    _set_session_cookie(response, token, settings)

    return LoginResult(
        user=_to_user_out(user),
        return_to=safe_return_to(payload.return_to),
    )


@router.post("/logout", response_model=LogoutResult)
def logout(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LogoutResult:
    _clear_session_cookie(response, settings)
    _clear_cas_state_cookie(response, settings)

    logout_url = cas.build_logout_url(settings) if settings.auth_mode == "cas" else None
    return LogoutResult(logout_url=logout_url)


@router.get("/cas/login")
def cas_login(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    if settings.auth_mode != "cas":
        return _login_error("cas_disabled")

    return_to = safe_return_to(request.query_params.get("returnTo"))
    popup = request.query_params.get("popup") in {"1", "true", "yes"}
    state_token = create_cas_state_token(
        return_to,
        settings,
        popup=popup,
    )

    result = RedirectResponse(url=cas.build_login_url(settings), status_code=307)
    _set_cas_state_cookie(result, state_token, settings)
    return result


@router.get("/cas/callback")
async def cas_callback(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    if settings.auth_mode != "cas":
        return _login_error("cas_disabled")

    state_token = request.cookies.get(CAS_STATE_COOKIE)
    state = read_cas_state_token(state_token, settings)
    if state is None:
        logger.warning("CAS callback tanpa state yang valid")
        return _login_error("cas_state_invalid")

    return_to = safe_return_to(state.return_to)
    popup = state.popup

    ticket = request.query_params.get("ticket")
    if not ticket:
        return _login_error("cas_ticket_missing", popup=popup)

    try:
        user = await cas.validate_ticket(settings, ticket)
    except cas.CASUnavailableError:
        logger.warning("CAS tidak dapat dihubungi saat validasi ticket")
        return _login_error("cas_unavailable", popup=popup)
    except cas.CASValidationError as exc:
        logger.warning("Validasi ticket CAS gagal: %s", exc.code or "UNKNOWN")
        return _login_error("cas_invalid_ticket", popup=popup)

    session_token = create_session_token(user, settings)

    if popup:
        url = (
            "/login/sso-complete?"
            + urlencode({"ok": "1", "returnTo": return_to})
        )
    else:
        url = return_to

    result = RedirectResponse(url=url, status_code=303)
    _set_session_cookie(result, session_token, settings)
    _clear_cas_state_cookie(result, settings)
    return result
