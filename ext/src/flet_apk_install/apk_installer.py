import flet as ft

__all__ = ["ApkInstaller"]


@ft.control("ApkInstaller")
class ApkInstaller(ft.Service):
    """Android only: opens the system installer for an APK file the app has downloaded itself.

    The file has to be in the app's own cache or files folder. Android asks the user to allow the
    app to install apps the first time; :meth:`can_install` tells whether that is already allowed.
    """

    async def can_install(self) -> bool:
        return bool(await self._invoke_method("can_install"))

    async def allow_settings(self) -> None:
        """Open the system page where the user allows this app to install apps."""
        await self._invoke_method("allow_settings")

    async def install(self, path: str) -> bool:
        """Show the installer for the APK at ``path``. True once it is on screen."""
        return bool(await self._invoke_method("install", {"path": path}))
