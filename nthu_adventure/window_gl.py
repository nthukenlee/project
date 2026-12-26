"""pyglet owns the OS window, callbacks and input focus."""
import time
import sys
from collections import defaultdict
import moderngl
import pygame
import pyglet
from pyglet.window import key
from .graphics import Canvas

KEYS={getattr(key,n):getattr(pygame,'K_'+n) for n in (
    'ESCAPE','UP','DOWN','LEFT','RIGHT','LSHIFT','RSHIFT','LCTRL','RCTRL',
    'F3','F11','SPACE','BACKSPACE','TAB','PAGEUP','PAGEDOWN','ENTER')
    if hasattr(pygame,'K_'+n)}
KEYS.update({key.ENTER:pygame.K_RETURN,key.NUM_ENTER:pygame.K_KP_ENTER})

class Desktop:
    def __init__(self,game,hidden=False):
        self.game=game
        self.keys=defaultdict(bool)
        self.buttons=[False]*3
        self.cursor=(640,360)
        self.window=w=pyglet.window.Window(1280,720,resizable=True,vsync=False,
            visible=False,caption='清華拾光  /  出口還開著     •     棒球場主線整合版')
        self.hidden=hidden
        self.minimized = False
        self.last_recovery = -10.
        self.recoveries = 0
        w.set_minimum_size(640,360)
        w.push_handlers(self)
        self.canvas=Canvas(moderngl.create_context(require=330))
        self.input_until = 0.
        self._ime = {}
        self.text_input(False)

    def text_input(self, active):
        """Keep IME composition scoped to name entry, on our own HWNDs only."""
        if sys.platform != "win32":
            return
        import ctypes
        associate = ctypes.WinDLL("imm32").ImmAssociateContext
        associate.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        associate.restype = ctypes.c_void_p
        for attr in ("_hwnd", "_view_hwnd"):
            hwnd = getattr(self.window, attr, None)
            if not hwnd:
                continue
            if active:
                if attr in self._ime:
                    associate(hwnd, self._ime.pop(attr))
            elif attr not in self._ime:
                self._ime[attr] = associate(hwnd, None)

    def on_expose(self):
        if hasattr(self, "canvas"):
            self.canvas.next_probe = 0

    def on_resize(self, width, height):
        self.on_expose()

    def get_size(self): return self.window.get_size()
    def set_fullscreen(self,value):
        if self.window.fullscreen!=value: self.window.set_fullscreen(value)

    def on_close(self):
        self.game.active=False
        return True

    def on_hide(self):
        self.minimized = True
        self.on_deactivate()

    def on_show(self):
        self.minimized = False
        self.on_activate()

    def on_activate(self):
        self.window.switch_to()
        if hasattr(self, "canvas"):
            self.canvas.next_probe = 0

    def present(self):
        game = self.game
        view = game.viewport()
        # Catch even a single bad frame during input or focus changes.
        if any(self.keys.values()) or any(self.buttons) or time.monotonic() < self.input_until:
            self.canvas.next_probe = 0
        if self.canvas.present(self.window, view):
            return
        self.window.switch_to()
        now = time.monotonic()
        if now - self.last_recovery >= 3.:
            self.last_recovery = now
            self.recoveries += 1
            previous = self.canvas
            self.canvas = game.canvas = Canvas(previous.ctx)
            previous.release()
        # Redraw the same game state. Never advance the simulation a second time.
        game.draw(game.mouse())
        # Never swap a second blank frame into the window.
        self.canvas.next_probe = 0
        if not self.canvas.present(self.window, view):
            self.canvas.next_probe = 0

    def on_deactivate(self):
        if hasattr(self.game,"sandbox"):self.game.sandbox.drag=""
        self.keys.clear()
        self.buttons[:]=[False]*3

    def on_key_press(self,symbol,modifiers):
        code=KEYS.get(symbol,symbol)
        self.input_until = time.monotonic() + .35
        if self.keys[code] and not self.game.name_focused:
            return True
        self.keys[code]=True
        if self.game.name_focused and code==pygame.K_v and modifiers & key.MOD_CTRL:
            self.game.append_name(self.window.get_clipboard_text())
        else:
            self.game.key(code,pygame.KMOD_CTRL if modifiers & key.MOD_CTRL else 0)
        return True

    def on_key_release(self,symbol,modifiers):
        self.input_until = time.monotonic() + .35
        self.keys[KEYS.get(symbol,symbol)]=False

    def on_text(self,text):
        if self.game.name_focused: self.game.append_name(text)

    def on_mouse_motion(self,x,y,*rest):
        self.cursor=(x,self.window.height-y)
        if self.game.scene=="sandbox":self.game.sandbox.slide(self.game.mouse()[0])

    on_mouse_drag=on_mouse_motion

    def on_mouse_press(self,x,y,button,modifiers):
        self.on_mouse_motion(x,y)
        if button in (1,4):
            i=0 if button==1 else 2
            # UI presses must not turn into held attacks after a modal closes.
            g=self.game
            modal = g.phone.app or g.upgrade_fade or g.scene not in ("play","combat","outbreak")
            if not modal:
                mode = {"play":g.field,"combat":g.combat,"outbreak":g.outbreak}[g.scene]
                modal = mode.page or not mode.run or mode.run.status!="battle"
            self.buttons[i]=not modal
            self.game.click(self.game.mouse(),i+1)

    def on_mouse_release(self,x,y,button,modifiers):
        if button==1:self.game.sandbox.drag=""
        if button in (1,4): self.buttons[0 if button==1 else 2]=False

    def on_mouse_scroll(self,x,y,dx,dy):
        if self.game.scene=='map': self.game.change_map_page(-int(dy))

    def run(self):
        g=self.game
        if not self.hidden: self.window.set_visible()
        prev=time.perf_counter()
        try:
            while g.active:
                start=time.perf_counter()
                self.window.dispatch_events()
                if not g.active: break
                dt=min(.05,start-prev)
                prev=start
                if ((self.minimized and not self.hidden)
                        or min(self.window.get_framebuffer_size()) <= 0
                        or min(self.window.get_size()) <= 0):
                    time.sleep(.05)
                    continue
                self.window.switch_to()
                g.update(dt)
                g.update_audio(dt)
                g.draw(g.mouse())
                g.present()
                left=1/60-(time.perf_counter()-start)
                if left>0: time.sleep(left)
        finally:
            if g.run_state: g.store.save(g.run_state)
            g.settings_save()
            g.audio.close()
            self.text_input(True)
            self.window.close()
            pygame.quit()

