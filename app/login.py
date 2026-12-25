"""One manual sign-in window at a time. Browser state travels only in encrypted form."""

import asyncio
import queue
import subprocess
import sys
import threading
import uuid

from app import config, netguard, processes, profiles, vault

TIMEOUT = 600


class LoginWindow:
    def __init__(self):
        self.lock = threading.RLock()
        self.worker = self.timer = self.ticket = self.login = None

    def open(self, login):
        with self.lock:
            if self.worker and self.worker.process.poll() is not None:
                self.cancel()
            if self.worker:
                raise profiles.ProfileError("Finish or cancel the current sign-in first.")
            if login.profile_id:
                profiles.read(login.profile_id, login.address)
            try:
                vault.seal_private("")  # prepare the key before starting the worker
                self.ticket = uuid.uuid4().hex
                self.login = login
                self.worker = processes.start([sys.executable, "-m", "app.login"], kind="login",
                                              ident=self.ticket, cwd=config.ROOT, stdin=subprocess.PIPE,
                                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                self.worker.process.stdin.write(login.model_dump_json().encode() + b"\n")
                self.worker.process.stdin.flush()
                self.timer = threading.Timer(TIMEOUT, self.cancel, args=(self.ticket,))
                self.timer.daemon = True
                self.timer.start()
                return self.ticket
            except (OSError, vault.VaultError):
                self.cancel()
                raise profiles.ProfileError("Cannot open sign-in. Check Chromium and the credential store.") from None

    def finish(self, ticket):
        with self.lock:
            if not self.worker or ticket != self.ticket:
                raise profiles.ProfileError("Sign-in window expired. Open a new window.")
            try:
                output, _ = self.worker.process.communicate(input=b"save\n", timeout=30)
                if self.worker.process.returncode or not output:
                    raise profiles.ProfileError("Session not saved. Sign in on the same HTTPS site and keep the window open.")
                return profiles.save(output.strip(), self.login)
            except (OSError, subprocess.TimeoutExpired):
                raise profiles.ProfileError("No response from the sign-in window. Start again.") from None
            finally:
                self.cancel()

    def cancel(self, ticket=None):
        with self.lock:
            if not self.worker or ticket is not None and ticket != self.ticket:
                return
            if self.timer:
                self.timer.cancel()
            worker = self.worker
            self.worker = self.timer = self.ticket = self.login = None
            if worker.process.poll() is None:
                worker.stop()
            worker.clean_up()


async def manual(login, commands):
    from playwright.async_api import async_playwright
    from app.engine import browsercap, browserguard, guard
    from app.engine.extract import looks_like_challenge

    budget = guard.new_budget()
    proxy = browserguard.GuardProxy(budget)
    proxy.session_origin = netguard.check_url(login.address).origin
    proxy.start()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False, proxy=proxy.browser_settings,
                env=processes.browser_environment(), args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
            context = None
            try:
                context = await browser.new_context(accept_downloads=False, service_workers="block")
                page = await context.new_page()
                await browsercap.attach(page)
                await page.goto(login.address, wait_until="domcontentloaded", timeout=config.REQUEST_TIMEOUT * 1000)
                while not page.is_closed() and not budget.exceeded:
                    try:
                        command = commands.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(0.25)
                        continue
                    if (command == b"save" and profiles.origin(page.url) == profiles.origin(login.address)
                            and not await page.locator('input[type="password"]:visible').count()
                            and not looks_like_challenge(await page.content())):
                        return profiles.seal(login, await context.cookies())
                    break
            finally:
                try:
                    if context is not None:
                        await browsercap.drain(context)
                        async with asyncio.timeout(3):
                            await context.close()
                finally:
                    await browser.close()
    finally:
        proxy.stop()


def main():
    login = profiles.Login.model_validate_json(sys.stdin.buffer.readline())
    commands = queue.Queue()
    threading.Thread(target=lambda: commands.put(sys.stdin.buffer.readline().strip()), daemon=True).start()
    token = asyncio.run(asyncio.wait_for(manual(login, commands), TIMEOUT))
    if token:
        sys.stdout.buffer.write(token.encode())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)  # never echo browser diagnostics or redirect addresses
