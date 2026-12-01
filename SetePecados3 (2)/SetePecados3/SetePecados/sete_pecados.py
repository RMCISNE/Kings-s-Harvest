#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OS SETE PECADOS - O Cavaleiro   (versão 0.2: Fases 1 e 2)

Um metroidvania 2D inspirado em Hollow Knight, feito só com formas
geométricas do Pygame (sem imagens externas).

Requisitos:  pip install pygame
Executar:    python sete_pecados.py

CONTROLES
  Mover ........ setas ou A / D
  Pular ........ Espaço, Z ou K   (segure para pular mais alto)
  Atacar ....... X ou J           (segure ↑ = golpe para cima;
                                   segure ↓ no ar = golpe para baixo, quica nos inimigos)
  Dash ......... C, L ou Shift
  Curar ........ segure F (gasta 33 de alma, que se ganha acertando inimigos)
  Descansar .... E perto de um banco (restaura a vida e salva o checkpoint)
  Pausa ........ Esc

COMO ADICIONAR AS PRÓXIMAS FASES
  1. Crie uma função build_xxx_level() parecida com build_sloth_level().
  2. Crie uma classe de chefe parecida com Sloth (mesmos atributos/métodos).
  3. Acrescente um dicionário na lista LEVELS (no final do arquivo, antes de main).
"""
import math
import random
import sys

import pygame

# --------------------------------------------------------------------------
# Constantes
# --------------------------------------------------------------------------
W, H = 1024, 576
TILE = 32
FPS = 60
GRAV = 2100.0
MAX_FALL = 950.0

JUMP_KEYS = {pygame.K_SPACE, pygame.K_z, pygame.K_k}
ATTACK_KEYS = {pygame.K_x, pygame.K_j}
DASH_KEYS = {pygame.K_c, pygame.K_l, pygame.K_LSHIFT}
CONFIRM_KEYS = {pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_z}

# (nome, cor da fruta) na ordem das fases
SINS = [
    ("Preguiça", (110, 200, 175)),
    ("Gula", (240, 150, 50)),
    ("Inveja", (125, 205, 70)),
    ("Ganância", (240, 205, 60)),
    ("Luxúria", (235, 90, 160)),
    ("Ira", (225, 60, 50)),
    ("Orgulho", (165, 115, 235)),
]

FONTS = {}


class FX:
    """Efeitos globais de 'game feel'."""
    shake = 0.0
    hitstop = 0.0


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def sign(v):
    return (v > 0) - (v < 0)


def approach(v, target, step):
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def box(x, y, w, h):
    """Retângulo em unidades de tile."""
    return pygame.Rect(x * TILE, y * TILE, w * TILE, h * TILE)


def draw_text(surf, s, font, color, pos, center=False, shadow=True):
    img = font.render(s, True, color)
    r = img.get_rect(center=pos) if center else img.get_rect(topleft=pos)
    if shadow:
        surf.blit(font.render(s, True, (0, 0, 0)), r.move(2, 2))
    surf.blit(img, r)
    return r


def wrap_text(text, font, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if font.size(test)[0] <= width:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_bg(top, bottom):
    s = pygame.Surface((W, H))
    for y in range(H):
        s.fill(mix(top, bottom, y / H), (0, y, W, 1))
    return s


# --------------------------------------------------------------------------
# Partículas
# --------------------------------------------------------------------------
class Particles:
    def __init__(self):
        self.items = []

    def burst(self, x, y, n, color, speed=220, life=0.5, size=4, gravity=300, up=0.0):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(0.3, 1.0) * speed
            self.items.append([x, y, math.cos(a) * s, math.sin(a) * s - up,
                               life * random.uniform(0.6, 1.2), life, color, size, gravity])

    def update(self, dt):
        for p in self.items:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += p[8] * dt
            p[4] -= dt
        self.items = [p for p in self.items if p[4] > 0]

    def draw(self, surf, cam):
        for p in self.items:
            k = max(0.0, p[4] / p[5])
            sz = max(1, int(p[7] * k))
            pygame.draw.rect(surf, p[6], (int(p[0] - cam[0]), int(p[1] - cam[1]), sz, sz))


# --------------------------------------------------------------------------
# Corpo físico com colisão em tiles
# --------------------------------------------------------------------------
class Body:
    w = h = 10
    x = y = 0.0
    vx = vy = 0.0

    @property
    def rect(self):
        return pygame.Rect(round(self.x), round(self.y), self.w, self.h)

    def move(self, dt, solids):
        """Move com colisão por eixo. Retorna (bateu_em_x, no_chão, bateu_em_y)."""
        hit_x = ground = hit_y = False
        self.x += self.vx * dt
        r = self.rect
        for s in solids:
            if r.colliderect(s):
                if self.vx > 0:
                    self.x = s.left - self.w
                    hit_x = True
                elif self.vx < 0:
                    self.x = s.right
                    hit_x = True
                r = self.rect
        self.y += self.vy * dt
        r = self.rect
        for s in solids:
            if r.colliderect(s):
                if self.vy > 0:
                    self.y = s.top - self.h
                    ground = True
                    hit_y = True
                elif self.vy < 0:
                    self.y = s.bottom
                    hit_y = True
                r = self.rect
        if hit_y:
            self.vy = 0.0
        return hit_x, ground, hit_y


# --------------------------------------------------------------------------
# Jogador: o Cavaleiro
# --------------------------------------------------------------------------
class Player(Body):
    w, h = 22, 40

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.face = 1
        self.on_ground = False
        self.max_hp, self.hp = 5, 5
        self.soul = 0
        self.coyote = self.jbuf = 0.0
        self.jumping = False
        self.dash_t = self.dash_cd = 0.0
        self.dash_dir = 1
        self.air_dash = True
        self.atk_t = self.atk_cd = 0.0
        self.atk_dir = (1, 0)
        self.atk_hits = set()
        self.inv = self.stun = self.heal_t = 0.0
        self.dead = False
        self.safe = (x, y)

    # ---- dano -----------------------------------------------------------
    def hurt(self, dmg, src_x):
        if self.inv > 0 or self.dash_t > 0 or self.dead:
            return False
        self.hp -= dmg
        self.inv = 1.3
        self.stun = 0.25
        self.heal_t = 0.0
        self.atk_t = 0.0
        self.vx = 340 * (1 if self.rect.centerx >= src_x else -1)
        self.vy = -330
        FX.hitstop = 0.12
        FX.shake = 10
        if self.hp <= 0:
            self.dead = True
        return True

    def respawn_safe(self):
        self.x, self.y = self.safe
        self.vx = self.vy = 0.0
        self.stun = 0.3

    # ---- ataque ---------------------------------------------------------
    def attack_rect(self):
        r = self.rect
        dx, dy = self.atk_dir
        if dx:
            w, h = 64, 46
            left = r.right - 4 if dx > 0 else r.left - w + 4
            return pygame.Rect(left, r.centery - h // 2, w, h)
        w, h = 50, 64
        top = r.top - h + 6 if dy < 0 else r.bottom - 6
        return pygame.Rect(r.centerx - w // 2, top, w, h)

    def on_hit_landed(self, dx, dy):
        self.soul = min(99, self.soul + 11)
        FX.hitstop = max(FX.hitstop, 0.05)
        FX.shake = max(FX.shake, 3)
        if dy > 0:  # pogo
            self.vy = -640
            self.air_dash = True
            self.jumping = False

    # ---- atualização ----------------------------------------------------
    def update(self, dt, keys, pressed, solids, world):
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        up = keys[pygame.K_UP] or keys[pygame.K_w]
        down = keys[pygame.K_DOWN] or keys[pygame.K_s]
        jump_down = any(keys[k] for k in JUMP_KEYS)
        ax = int(bool(right)) - int(bool(left))

        self.coyote = max(0.0, self.coyote - dt)
        self.jbuf = max(0.0, self.jbuf - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.atk_cd = max(0.0, self.atk_cd - dt)
        self.atk_t = max(0.0, self.atk_t - dt)
        self.inv = max(0.0, self.inv - dt)
        if self.stun > 0:
            self.stun -= dt
        free = self.stun <= 0

        # cura
        healing = bool(free and keys[pygame.K_f] and self.on_ground and self.soul >= 33
                       and self.hp < self.max_hp and self.dash_t <= 0)
        if healing:
            self.heal_t += dt
            if random.random() < 0.4:
                world.particles.burst(self.rect.centerx, self.rect.centery, 1, (170, 220, 255),
                                      60, 0.5, 3, -150)
            if self.heal_t >= 0.9:
                self.hp += 1
                self.soul -= 33
                self.heal_t = 0.0
                world.particles.burst(self.rect.centerx, self.rect.centery, 14, (200, 235, 255), 160, 0.6, 4, 0)
        else:
            self.heal_t = 0.0

        # dash
        if (free and pressed & DASH_KEYS and self.dash_cd <= 0 and not healing
                and (self.on_ground or self.air_dash)):
            self.dash_t = 0.16
            self.dash_cd = 0.45
            self.dash_dir = ax if ax else self.face
            self.face = self.dash_dir
            if not self.on_ground:
                self.air_dash = False
            world.particles.burst(self.rect.centerx, self.rect.centery, 8, (230, 230, 240), 120, 0.3, 4, 0)

        # movimento horizontal / gravidade
        if self.dash_t > 0:
            self.dash_t -= dt
            self.vx = self.dash_dir * 780
            self.vy = 0.0
            world.particles.burst(self.rect.centerx, self.rect.centery, 1, (200, 200, 220), 20, 0.25, 6, 0)
        else:
            if free:
                target = 0 if healing else ax * 290
                self.vx = approach(self.vx, target, (3400 if self.on_ground else 2600) * dt)
                if ax and not healing:
                    self.face = ax
            else:
                self.vx = approach(self.vx, 0, 600 * dt)
            self.vy = min(self.vy + GRAV * dt, MAX_FALL)

        # pulo (buffer + coyote + altura variável)
        if pressed & JUMP_KEYS:
            self.jbuf = 0.12
        if free and self.jbuf > 0 and self.coyote > 0 and self.dash_t <= 0 and not healing:
            self.vy = -780
            self.jbuf = self.coyote = 0.0
            self.jumping = True
            world.particles.burst(self.rect.centerx, self.rect.bottom, 6, (150, 160, 170), 90, 0.3, 3, 100)
        if self.jumping and not jump_down:
            self.vy = max(self.vy, -240)
            self.jumping = False
        if self.vy >= 0:
            self.jumping = False

        # ataque
        if free and pressed & ATTACK_KEYS and self.atk_cd <= 0 and not healing:
            if up:
                d = (0, -1)
            elif down and not self.on_ground:
                d = (0, 1)
            else:
                d = (self.face, 0)
            self.atk_dir = d
            self.atk_t = 0.16
            self.atk_cd = 0.32
            self.atk_hits = set()

        pull = getattr(world, "pull", 0.0)  # sucção de chefes (ex.: Glutão)
        self.vx += pull
        hx, ground, _ = self.move(dt, solids)
        self.vx -= pull
        self.on_ground = ground
        if ground:
            self.coyote = 0.1
            self.air_dash = True
        if hx:
            self.vx = 0.0
            if self.dash_t > 0:
                self.dash_t = 0.0

        # lembra o último ponto seguro (para voltar depois dos espinhos)
        if self.on_ground and not any(sp.inflate(90, 60).colliderect(self.rect) for sp in world.data["spikes"]):
            self.safe = (self.x, self.y)

    # ---- desenho --------------------------------------------------------
    def draw(self, surf, cam):
        if self.inv > 0 and int(self.inv * 18) % 2 == 0:
            return
        r = self.rect.move(-cam[0], -cam[1])
        cx, top = r.centerx, r.top
        pale, dark = (236, 236, 242), (18, 18, 28)
        # capa
        pygame.draw.polygon(surf, dark, [(r.left, r.bottom), (r.left + 3, top + 20),
                                         (r.right - 3, top + 20), (r.right, r.bottom)])
        pygame.draw.polygon(surf, (40, 40, 60), [(r.left + 5, r.bottom), (cx, top + 24), (r.right - 5, r.bottom)])
        # chifres
        pygame.draw.polygon(surf, pale, [(cx - 9, top + 6), (cx - 18, top - 13), (cx - 3, top + 3)])
        pygame.draw.polygon(surf, pale, [(cx + 9, top + 6), (cx + 18, top - 13), (cx + 3, top + 3)])
        # cabeça + olhos
        pygame.draw.circle(surf, pale, (cx, top + 14), 13)
        ex = self.face * 4
        pygame.draw.ellipse(surf, dark, (cx - 10 + ex, top + 9, 7, 10))
        pygame.draw.ellipse(surf, dark, (cx + 3 + ex, top + 9, 7, 10))
        # prego (espada)
        if self.atk_t <= 0:
            hx = r.right + 2 if self.face > 0 else r.left - 2
            pygame.draw.line(surf, (210, 210, 225), (hx - self.face * 4, r.centery + 8),
                             (hx + self.face * 14, r.centery + 2), 3)
        # cura: brilho
        if self.heal_t > 0:
            pygame.draw.circle(surf, (170, 220, 255), (cx, r.centery), int(20 + 6 * math.sin(self.heal_t * 20)), 2)

    def draw_slash(self, surf, cam):
        if self.atk_t <= 0:
            return
        ar = self.attack_rect().move(-cam[0], -cam[1])
        k = self.atk_t / 0.16
        s = pygame.Surface(ar.size, pygame.SRCALPHA)
        pygame.draw.ellipse(s, (255, 255, 255, int(150 * k)), s.get_rect())
        pygame.draw.ellipse(s, (255, 255, 255, int(230 * k)), s.get_rect(), 3)
        surf.blit(s, ar.topleft)


# --------------------------------------------------------------------------
# Inimigos comuns
# --------------------------------------------------------------------------
class Walker(Body):
    """Besouro de patrulha: anda e vira ao bater na parede ou na beira."""
    w, h = 32, 26

    def __init__(self, x, floor_y):
        self.x, self.y = float(x), float(floor_y - self.h)
        self.vx = self.vy = 0.0
        self.dir = random.choice((-1, 1))
        self.hp = 3
        self.alive = True
        self.flash = 0.0
        self.kb = 0.0

    def hurt(self, dmg, dirx):
        self.hp -= dmg
        self.flash = 0.12
        self.kb = 0.2
        self.vx = (dirx or 1) * 230
        self.vy = -180
        if self.hp <= 0:
            self.alive = False
        return True

    def update(self, dt, solids, player):
        self.flash = max(0.0, self.flash - dt)
        if self.kb > 0:
            self.kb -= dt
        else:
            self.vx = self.dir * 70
        self.vy = min(self.vy + GRAV * dt, MAX_FALL)
        hx, ground, _ = self.move(dt, solids)
        if self.kb <= 0:
            if hx:
                self.dir *= -1
            elif ground:
                r = self.rect
                probe = pygame.Rect(r.centerx + self.dir * (self.w // 2 + 4), r.bottom + 2, 4, 4)
                if not any(probe.colliderect(s) for s in solids):
                    self.dir *= -1

    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        col = (240, 240, 240) if self.flash > 0 else (120, 70, 90)
        pygame.draw.ellipse(surf, col, r)
        pygame.draw.ellipse(surf, (70, 35, 55), r.inflate(-10, -12).move(0, 3))
        ex = r.centerx + self.dir * 8
        pygame.draw.circle(surf, (255, 220, 120), (ex, r.centery - 3), 3)
        for k in (-10, 0, 10):  # perninhas
            pygame.draw.line(surf, (60, 30, 45), (r.centerx + k, r.bottom - 2), (r.centerx + k - 3, r.bottom + 4), 2)


class Flyer(Body):
    """Mosquito sonolento: paira, e persegue devagar quando você chega perto."""
    w, h = 28, 24

    def __init__(self, x, y):
        self.hx, self.hy = float(x), float(y)
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.kvx = self.kvy = 0.0
        self.hp = 2
        self.alive = True
        self.flash = 0.0
        self.t = random.uniform(0, 6)

    def hurt(self, dmg, dirx):
        self.hp -= dmg
        self.flash = 0.12
        self.kvx, self.kvy = (dirx or 1) * 320, -120
        if self.hp <= 0:
            self.alive = False
        return True

    def update(self, dt, solids, player):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        pc = player.rect.center
        mx, my = self.x + self.w / 2, self.y + self.h / 2
        dist = math.hypot(pc[0] - mx, pc[1] - my)
        if dist < 360 and not player.dead:
            tx, ty, spd = pc[0], pc[1], 115
        else:
            tx = self.hx + math.sin(self.t * 1.2) * 40
            ty = self.hy + math.cos(self.t * 1.7) * 18
            spd = 70
        dx, dy = tx - mx, ty - my
        d = math.hypot(dx, dy) or 1
        self.x += (dx / d * spd + self.kvx) * dt
        self.y += (dy / d * spd + math.sin(self.t * 7) * 40 + self.kvy) * dt
        k = 0.85 ** (dt * 60)
        self.kvx *= k
        self.kvy *= k

    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        col = (245, 245, 245) if self.flash > 0 else (150, 110, 170)
        flap = math.sin(self.t * 30) * 5
        pygame.draw.ellipse(surf, (200, 190, 225), (r.left - 6, r.top - 4 + flap, 16, 10))
        pygame.draw.ellipse(surf, (200, 190, 225), (r.right - 10, r.top - 4 - flap, 16, 10))
        pygame.draw.ellipse(surf, col, r)
        pygame.draw.circle(surf, (255, 230, 140), (r.centerx + (6 if self.vx + self.kvx >= 0 else -6), r.centery - 2), 3)


# --------------------------------------------------------------------------
# Projéteis
# --------------------------------------------------------------------------
class Projectile:
    def __init__(self, x, y, vx, vy, w, h, kind="spore", life=5.0, breakable=True, grav=0.0):
        self.x, self.y = x, y  # centro
        self.vx, self.vy = vx, vy
        self.w, self.h = w, h
        self.kind, self.life, self.breakable, self.grav = kind, life, breakable, grav
        self.age = 0.0
        self.dead = False

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w / 2), int(self.y - self.h / 2), self.w, self.h)

    def update(self, dt, solids):
        self.age += dt
        self.life -= dt
        self.vy += self.grav * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.life <= 0:
            self.dead = True
        r = self.rect
        for s in solids:
            if r.colliderect(s):
                self.dead = True
                break

    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        if self.kind == "spore":
            pulse = 1 + 0.15 * math.sin(self.age * 10)
            rad = int(self.w / 2 * pulse)
            pygame.draw.circle(surf, (120, 100, 170), r.center, rad + 3)
            pygame.draw.circle(surf, (205, 190, 245), r.center, rad)
            surf.blit(FONTS["small"].render("z", True, (70, 50, 110)), (r.centerx - 4, r.centery - 8))
        elif self.kind == "food":
            pygame.draw.circle(surf, (120, 60, 30), r.center, self.w // 2 + 3)
            pygame.draw.circle(surf, (240, 170, 70), r.center, self.w // 2)
            pygame.draw.circle(surf, (255, 230, 160), (r.centerx - 3, r.centery - 3), 3)
        else:  # onda de choque
            peak = 10 + 5 * math.sin(self.age * 25)
            pts = [(r.left, r.bottom), (r.centerx - 4, r.top - peak + 6), (r.centerx + 4, r.top - peak),
                   (r.right, r.bottom)]
            pygame.draw.polygon(surf, (205, 195, 235), pts)
            pygame.draw.polygon(surf, (255, 255, 255), pts, 2)


# --------------------------------------------------------------------------
# Fruta (recompensa do chefe)
# --------------------------------------------------------------------------
class Fruit:
    def __init__(self, x, y, color):
        self.x, self.y, self.color, self.t = x, y, color, 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - 14), int(self.y - 14 + math.sin(self.t * 3) * 6), 28, 28)

    def update(self, dt):
        self.t += dt

    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        glow = pygame.Surface((120, 120), pygame.SRCALPHA)
        a = int(60 + 30 * math.sin(self.t * 4))
        pygame.draw.circle(glow, (*self.color, a), (60, 60), 58)
        pygame.draw.circle(glow, (*self.color, a + 30), (60, 60), 34)
        surf.blit(glow, (r.centerx - 60, r.centery - 60))
        pygame.draw.circle(surf, self.color, r.center, 14)
        pygame.draw.circle(surf, (255, 255, 255), (r.centerx - 5, r.centery - 5), 4)
        pygame.draw.polygon(surf, (70, 150, 80), [(r.centerx, r.top + 1), (r.centerx + 12, r.top - 7),
                                                  (r.centerx + 5, r.top + 4)])


# --------------------------------------------------------------------------
# CHEFE 1: A Grande Preguiça
# --------------------------------------------------------------------------
class Boss(Body):
    """Base dos chefes: estados em self.state, vida, dano, barra de vida."""
    name = "Chefe"
    DAMAGING = ()   # estados em que o corpo do chefe machuca
    NO_HURT = ("asleep", "waking", "roar", "dying")   # estados em que ele é invulnerável

    @property
    def damaging(self):
        return self.state in self.DAMAGING

    @property
    def vulnerable(self):
        return self.state not in self.NO_HURT

    def wake(self):
        self.state = "waking"
        self.t = 1.8

    def hurt(self, dmg, dirx):
        if not self.vulnerable:
            return False
        self.hp -= dmg
        self.flash = 0.08
        if self.hp <= 0:
            self.state = "dying"
            self.t = 2.4
            self.vx = 0.0
            FX.shake = 14
        return True

    def arena_x(self, world):
        return world.data["gate"].right + 40, world.w - TILE - 40

    def draw_bar(self, surf):
        bw, bh = 520, 12
        x, y = (W - bw) // 2, H - 44
        draw_text(surf, self.name, FONTS["small"], (235, 235, 240), (W // 2, y - 14), center=True)
        pygame.draw.rect(surf, (20, 20, 28), (x - 3, y - 3, bw + 6, bh + 6))
        pygame.draw.rect(surf, (70, 30, 40), (x, y, bw, bh))
        fill = int(bw * max(0, self.hp) / self.max_hp)
        pygame.draw.rect(surf, (225, 225, 235), (x, y, fill, bh))
        pygame.draw.rect(surf, (140, 140, 160), (x - 3, y - 3, bw + 6, bh + 6), 2)


class Sloth(Boss):
    name = "A Grande Preguiça"
    w, h = 96, 112
    DAMAGING = ("idle", "charge_tel", "charge", "slam_tel", "slam", "yawn_tel", "yawn")

    def __init__(self, x, floor_y):
        self.x, self.y = float(x), float(floor_y - self.h)
        self.vx = self.vy = 0.0
        self.max_hp = self.hp = 24
        self.state = "asleep"
        self.t = 0.0
        self.alive = True
        self.flash = 0.0
        self.face = -1
        self.dir = -1
        self.enraged = False
        self.last = None
        self.timer2 = 0.0
        self.anim = 0.0

    def choose(self):
        opts = [a for a in ("charge", "slam", "yawn") if a != self.last]
        a = random.choice(opts)
        self.last = a
        sp = 1.35 if self.enraged else 1.0
        if a == "charge":
            self.state, self.t = "charge_tel", 0.85 / sp
        elif a == "slam":
            self.state, self.t = "slam_tel", 0.95 / sp
        else:
            self.state, self.t = "yawn_tel", 0.8 / sp

    def slam(self, world):
        FX.shake = 12
        fy = self.rect.bottom
        spd = 310 if self.enraged else 250
        for d in (-1, 1):
            world.projectiles.append(Projectile(self.rect.centerx + d * 56, fy - 16, d * spd, 0, 30, 32,
                                                kind="wave", life=3.5, breakable=False))
        if self.enraged:
            lo, hi = self.arena_x(world)
            for _ in range(4):
                world.projectiles.append(Projectile(random.uniform(lo, hi), 70, 0, 130, 24, 24,
                                                    kind="spore", life=6))
        world.particles.burst(self.rect.centerx, fy, 22, (160, 170, 190), 260, 0.6, 5, 400, 120)

    def spit(self, world, player):
        ox, oy = self.rect.centerx + self.face * 30, self.rect.top + 52
        tx, ty = player.rect.center
        ang = math.atan2(ty - oy, tx - ox)
        spd = 200 if self.enraged else 165
        for k in (-1, 0, 1):
            a = ang + k * 0.30
            world.projectiles.append(Projectile(ox, oy, math.cos(a) * spd, math.sin(a) * spd, 24, 24,
                                                kind="spore", life=5))
        if self.enraged:
            lo, hi = self.arena_x(world)
            world.projectiles.append(Projectile(random.uniform(lo, hi), 70, 0, 150, 24, 24, kind="spore", life=6))

    def update(self, dt, solids, player, world):
        self.anim += dt
        self.flash = max(0.0, self.flash - dt)
        st = self.state
        if st == "asleep":
            return
        self.t -= dt
        sp = 1.35 if self.enraged else 1.0

        # fase 2 aos 50% de vida
        if (not self.enraged and self.hp <= self.max_hp // 2 and st in ("idle", "tired")):
            self.enraged = True
            self.state, self.t = "roar", 1.2
            self.vx = 0.0
            FX.shake = 12
            world.toast("A Preguiça acordou de verdade!")
            return

        pcx = player.rect.centerx
        if st == "waking":
            if self.t <= 0:
                self.state, self.t = "idle", 0.8
        elif st == "roar":
            FX.shake = max(FX.shake, 4)
            if self.t <= 0:
                self.state, self.t = "idle", 0.5
        elif st == "idle":
            self.face = 1 if pcx > self.rect.centerx else -1
            self.vx = 0.0
            if self.t <= 0:
                self.choose()
        elif st == "charge_tel":
            self.vx = 0.0
            if self.t <= 0:
                self.state, self.t = "charge", 1.6
                self.dir = self.face
        elif st == "charge":
            self.vx = self.dir * (440 if self.enraged else 340)
            if int(self.anim * 30) % 3 == 0:
                world.particles.burst(self.rect.centerx, self.rect.bottom - 4, 1, (150, 160, 170), 60, 0.4, 5, 0)
        elif st == "tired":
            self.vx = 0.0
            if self.t <= 0:
                self.state, self.t = "idle", 0.4
        elif st == "slam_tel":
            self.vx = 0.0
            if self.t <= 0:
                self.slam(world)
                self.state, self.t = "slam", 0.55
        elif st == "slam":
            if self.t <= 0:
                self.state, self.t = "idle", 0.6 / sp
        elif st == "yawn_tel":
            self.vx = 0.0
            self.face = 1 if pcx > self.rect.centerx else -1
            if self.t <= 0:
                self.state, self.t, self.timer2 = "yawn", 1.3, 0.0
        elif st == "yawn":
            self.timer2 -= dt
            if self.timer2 <= 0:
                self.spit(world, player)
                self.timer2 = 0.42 / sp
            if self.t <= 0:
                self.state, self.t = "idle", 0.6 / sp
        elif st == "dying":
            FX.shake = max(FX.shake, 5)
            world.particles.burst(self.rect.centerx + random.uniform(-40, 40),
                                  self.rect.centery + random.uniform(-40, 40), 2, (190, 210, 190), 160, 0.8, 5, 100)
            if self.t <= 0:
                self.alive = False

        self.vy = min(self.vy + GRAV * dt, MAX_FALL)
        hx, _, _ = self.move(dt, solids)
        if self.state == "charge" and (hx or self.t <= 0):
            if hx:
                FX.shake = 10
                world.particles.burst(self.rect.centerx + self.dir * 48, self.rect.centery, 16,
                                      (160, 170, 190), 240, 0.6, 5, 200)
            self.state, self.t = "tired", (1.0 if self.enraged else 1.4)
            self.vx = 0.0

    # ---- desenho --------------------------------------------------------
    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        st, f = self.state, self.face
        flash = self.flash > 0
        body = (240, 240, 240) if flash else (74, 94, 80)
        fur = (245, 245, 245) if flash else (104, 128, 108)
        sleepy = st in ("asleep", "tired", "waking")
        lean = 0
        if st == "charge_tel":
            lean = -f * 14 + random.randint(-2, 2)
        if st == "dying":
            lean = random.randint(-4, 4)
        cx = r.centerx + lean

        # corpo
        pygame.draw.ellipse(surf, body, pygame.Rect(r.left + lean, r.top + 28, r.w, r.h - 28))
        # braços
        sh_y = r.top + 56
        for side in (-1, 1):
            sx = cx + side * 34
            if st == "slam_tel":
                end = (sx + side * 6, r.top - 34)
            elif st == "slam":
                end = (sx + f * 30, r.bottom - 4)
            elif st in ("charge", "charge_tel"):
                end = (sx + f * 52, r.bottom - 26)
            elif st == "roar":
                end = (sx + side * 40, r.top - 10)
            else:
                end = (sx + side * 8, r.bottom - 6)
            pygame.draw.line(surf, body, (sx, sh_y), end, 18)
            for k in (-7, 0, 7):
                pygame.draw.line(surf, (232, 232, 215), (end[0] + k, end[1]), (end[0] + k + f * 2, end[1] + 15), 3)
        # cabeça
        hc = (cx + f * 16, r.top + 32)
        pygame.draw.circle(surf, fur, hc, 29)
        pygame.draw.ellipse(surf, (40, 34, 42), (hc[0] - 21 + f * 6, hc[1] - 7, 42, 28))
        for side in (-1, 1):
            ex, ey = hc[0] + side * 11 + f * 6, hc[1] + 5
            if sleepy:
                pygame.draw.line(surf, (230, 230, 200), (ex - 5, ey + 1), (ex + 5, ey + 1), 2)
            else:
                eye = (255, 90, 70) if self.enraged else (240, 240, 170)
                pygame.draw.circle(surf, eye, (ex, ey), 5)
                if st in ("idle", "tired"):  # pálpebra caída
                    pygame.draw.rect(surf, (40, 34, 42), (ex - 6, ey - 6, 12, 6))
        if st in ("yawn_tel", "yawn"):
            pygame.draw.ellipse(surf, (20, 10, 18), (hc[0] - 11 + f * 6, hc[1] + 12, 22, 28))
            pygame.draw.ellipse(surf, (200, 90, 110), (hc[0] - 7 + f * 6, hc[1] + 26, 14, 10))
        if sleepy:
            for i in range(3):
                zt = (self.anim * 0.8 + i / 3) % 1
                draw_text(surf, "Z", FONTS["mid"], (200, 210, 235), (hc[0] + 30 + zt * 26, hc[1] - 30 - zt * 50))
        if st in ("charge_tel", "slam_tel", "yawn_tel"):
            draw_text(surf, "!", FONTS["big"], (255, 90, 80), (cx, r.top - 30), center=True)
        if st == "dying":
            pass



# --------------------------------------------------------------------------
# CHEFE 2: O Glutão
# --------------------------------------------------------------------------
class Glutton(Boss):
    name = "O Glutão"
    w, h = 120, 108
    DAMAGING = ("idle", "jump_tel", "air", "spit_tel", "spit", "inhale_tel", "inhale")

    def __init__(self, x, floor_y):
        self.x, self.y = float(x), float(floor_y - self.h)
        self.vx = self.vy = 0.0
        self.max_hp = self.hp = 28
        self.state = "asleep"
        self.t = 0.0
        self.alive = True
        self.flash = 0.0
        self.face = -1
        self.enraged = False
        self.last = None
        self.timer2 = 0.0
        self.anim = 0.0

    def choose(self):
        opts = [a for a in ("jump", "spit", "inhale") if a != self.last]
        a = random.choice(opts)
        self.last = a
        sp = 1.35 if self.enraged else 1.0
        self.state, self.t = {"jump": ("jump_tel", 0.7 / sp), "spit": ("spit_tel", 0.7 / sp),
                              "inhale": ("inhale_tel", 0.8 / sp)}[a]

    def mouth(self):
        r = self.rect
        return r.centerx + self.face * 44, r.top + 62

    def lob(self, world, player):
        ox, oy = self.rect.centerx + self.face * 40, self.rect.top + 40
        for k in (-1, 0, 1):
            tgt = player.rect.centerx + k * 90
            vx = clamp((tgt - ox) / 0.95, -400, 400)
            world.projectiles.append(Projectile(ox, oy, vx, -480, 22, 22, kind="food", life=4, grav=1000))

    def burp(self, world, player):
        ox, oy = self.mouth()
        base = math.atan2(player.rect.centery - oy, player.rect.centerx - ox)
        for k in (-2, -1, 0, 1, 2):
            a = base + k * 0.26
            world.projectiles.append(Projectile(ox, oy, math.cos(a) * 270, math.sin(a) * 270, 22, 22,
                                                kind="food", life=3.5))
        FX.shake = 8
        self.state, self.t = "burp", 0.5

    def land(self, world):
        FX.shake = 13
        fy = self.rect.bottom
        spd = 320 if self.enraged else 260
        for d in (-1, 1):
            world.projectiles.append(Projectile(self.rect.centerx + d * 70, fy - 16, d * spd, 0, 30, 32,
                                                kind="wave", life=3.5, breakable=False))
        if self.enraged:
            lo, hi = self.arena_x(world)
            for _ in range(4):
                world.projectiles.append(Projectile(random.uniform(lo, hi), 70, 0, 0, 22, 22,
                                                    kind="food", life=6, grav=450))
        world.particles.burst(self.rect.centerx, fy, 24, (190, 140, 100), 260, 0.6, 5, 400, 120)
        self.state, self.t, self.vx = "land", 0.5, 0.0

    def update(self, dt, solids, player, world):
        self.anim += dt
        self.flash = max(0.0, self.flash - dt)
        world.pull = 0.0
        st = self.state
        if st == "asleep":
            return
        self.t -= dt
        sp = 1.35 if self.enraged else 1.0
        solids = [s for s in solids if s.height > 20]   # ignora as plataformas finas da arena

        if not self.enraged and self.hp <= self.max_hp // 2 and st in ("idle", "full"):
            self.enraged = True
            self.state, self.t, self.vx = "roar", 1.2, 0.0
            FX.shake = 12
            world.toast("O Glutão ficou faminto!")
            return

        pcx, mcx = player.rect.centerx, self.rect.centerx
        if st == "waking":
            if self.t <= 0:
                self.state, self.t = "idle", 0.8
        elif st == "roar":
            FX.shake = max(FX.shake, 4)
            if self.t <= 0:
                self.state, self.t = "idle", 0.5
        elif st == "idle":
            self.face = 1 if pcx > mcx else -1
            self.vx = 0.0
            if self.t <= 0:
                self.choose()
        elif st == "jump_tel":
            self.vx = 0.0
            self.face = 1 if pcx > mcx else -1
            if self.t <= 0:
                self.vy = -950.0
                self.vx = clamp((pcx - mcx) / 0.9, -430, 430)
                self.state, self.t = "air", 3.0
        elif st == "land":
            self.vx = 0.0
            if self.t <= 0:
                self.state, self.t = "idle", 0.5 / sp
        elif st == "spit_tel":
            self.vx = 0.0
            self.face = 1 if pcx > mcx else -1
            if self.t <= 0:
                self.state, self.t, self.timer2 = "spit", 1.5, 0.0
        elif st == "spit":
            self.timer2 -= dt
            if self.timer2 <= 0:
                self.lob(world, player)
                self.timer2 = 0.5 / sp
            if self.t <= 0:
                self.state, self.t = "idle", 0.6 / sp
        elif st == "inhale_tel":
            self.vx = 0.0
            self.face = 1 if pcx > mcx else -1
            if self.t <= 0:
                self.state, self.t = "inhale", 1.9
        elif st == "inhale":
            self.face = 1 if pcx > mcx else -1
            world.pull = sign(mcx - pcx) * (270 if self.enraged else 220)
            if self.t <= 0:
                world.pull = 0.0
                self.burp(world, player)
        elif st == "burp":
            if self.t <= 0:
                self.state, self.t = "full", (1.2 if self.enraged else 1.7)
        elif st == "full":
            self.vx = 0.0
            if self.t <= 0:
                self.state, self.t = "idle", 0.4
        elif st == "dying":
            FX.shake = max(FX.shake, 5)
            world.particles.burst(mcx + random.uniform(-50, 50), self.rect.centery + random.uniform(-40, 40),
                                  2, (230, 170, 110), 160, 0.8, 5, 100)
            if self.t <= 0:
                self.alive = False

        self.vy = min(self.vy + GRAV * dt, MAX_FALL)
        hx, ground, _ = self.move(dt, solids)
        if self.state == "air":
            if hx:
                self.vx = 0.0
            if ground:
                self.land(world)

    def draw(self, surf, cam):
        r = self.rect.move(-cam[0], -cam[1])
        st, f = self.state, self.face
        flash = self.flash > 0
        body = (245, 245, 245) if flash else (150, 62, 52)
        belly = (250, 250, 250) if flash else (216, 142, 112)
        rr = r.copy()
        if st == "jump_tel" or st == "land":
            rr = pygame.Rect(r.left - 8, r.top + 18, r.w + 16, r.h - 18)
        elif st == "air":
            rr = pygame.Rect(r.left + 8, r.top - 6, r.w - 16, r.h + 10)
        elif st == "full":
            rr = r.inflate(20, 10).move(0, -2)
        elif st == "dying":
            rr = r.move(random.randint(-4, 4), 0)
        for sx in (-34, 34):
            pygame.draw.ellipse(surf, (100, 40, 40), (r.centerx + sx - 15, r.bottom - 16, 30, 18))
        pygame.draw.ellipse(surf, body, rr)
        pygame.draw.ellipse(surf, belly, rr.inflate(-46, -44).move(f * 8, 16))
        # olhos
        ey = rr.top + 30
        for side in (-1, 1):
            ex = rr.centerx + f * 20 + side * 15
            if st in ("asleep", "waking", "full"):
                pygame.draw.line(surf, (40, 16, 18), (ex - 6, ey), (ex + 6, ey), 3)
            else:
                pygame.draw.circle(surf, (250, 250, 240), (ex, ey), 8)
                pygame.draw.circle(surf, (255, 80, 60) if self.enraged else (40, 30, 30), (ex + f * 2, ey), 4)
        # boca
        mx, my = rr.centerx + f * 32, rr.top + 64
        if st in ("inhale_tel", "inhale", "spit_tel", "spit", "burp"):
            size = 38 if st in ("inhale", "inhale_tel") else 26
            pygame.draw.ellipse(surf, (40, 10, 18), (mx - size // 2, my - size // 2, size, size + 8))
            pygame.draw.ellipse(surf, (210, 80, 100), (mx - size // 4, my + 4, size // 2, size // 3))
        else:
            pygame.draw.line(surf, (60, 20, 24), (mx - 16, my + 4), (mx + 16, my + 4), 4)
            for k in (-10, -2, 6):
                pygame.draw.polygon(surf, (240, 235, 220), [(mx + k, my + 4), (mx + k + 6, my + 4), (mx + k + 3, my + 12)])
        if st == "inhale":   # linhas de sucção
            for i in range(7):
                t = (self.anim * 1.6 + i / 7) % 1
                px = mx + f * (260 * (1 - t))
                py = my + math.sin(i * 1.9) * (60 * (1 - t))
                pygame.draw.line(surf, (255, 255, 255), (px, py), (px - f * 22, py), 2)
        if st in ("jump_tel", "spit_tel", "inhale_tel"):
            draw_text(surf, "!", FONTS["big"], (255, 90, 80), (rr.centerx, r.top - 30), center=True)
        if st == "asleep":
            for i in range(3):
                zt = (self.anim * 0.8 + i / 3) % 1
                draw_text(surf, "Z", FONTS["mid"], (240, 200, 170), (rr.centerx + 40 + zt * 26, rr.top - zt * 50))


# --------------------------------------------------------------------------
# Fase 1: Cavernas Sonolentas
# --------------------------------------------------------------------------
def build_sloth_level():
    cols, rows = 100, 18
    solids = [
        box(0, 0, cols, 1), box(0, 0, 1, rows), box(cols - 1, 0, 1, rows),   # teto e paredes
        box(0, 16, 30, 2), box(34, 16, 66, 2), box(30, 17, 4, 1),            # chão + fosso
        box(10, 13, 4, 1), box(17, 11, 4, 1), box(24, 13, 3, 1),             # plataformas
        box(38, 13, 4, 1), box(45, 11, 4, 1), box(52, 13, 3, 1), box(58, 10, 4, 1),
        box(64, 13, 2, 3),                                                     # pilar
        pygame.Rect(82 * TILE, 12 * TILE, 4 * TILE, 12),                      # plataformas finas da arena
        pygame.Rect(91 * TILE, 12 * TILE, 4 * TILE, 12),
    ]
    return dict(
        cols=cols, rows=rows, solids=solids,
        spawn=(3 * TILE, 16 * TILE - 40),
        spikes=[pygame.Rect(30 * TILE, 17 * TILE - 18, 4 * TILE, 18)],
        benches=[pygame.Rect(7 * TILE, 16 * TILE - 36, 40, 36), pygame.Rect(71 * TILE, 16 * TILE - 36, 40, 36)],
        walkers=[18, 41, 48, 61],
        flyers=[(24, 8), (44, 7), (56, 8), (68, 8)],
        gate=pygame.Rect(76 * TILE, TILE, TILE, 15 * TILE),
        trigger_x=80 * TILE,
        boss_x=92 * TILE, floor_y=16 * TILE,
    )


THEME_SLOTH = dict(
    top=(16, 18, 36), bottom=(40, 54, 72), far=(28, 36, 60), near=(22, 28, 48),
    tile=(46, 58, 72), edge=(112, 156, 146), mote=(150, 200, 210),
)


def build_gluttony_level():
    cols, rows = 100, 18
    solids = [
        box(0, 0, cols, 1), box(0, 0, 1, rows), box(cols - 1, 0, 1, rows),   # teto e paredes
        box(0, 16, 22, 2), box(26, 16, 22, 2), box(52, 16, 48, 2),           # chão
        box(22, 17, 4, 1), box(48, 17, 4, 1),                                # fundo dos fossos
        box(9, 13, 4, 1), box(15, 11, 4, 1), box(29, 13, 5, 1),              # mesas (plataformas)
        box(37, 10, 4, 1), box(43, 13, 3, 1), box(55, 13, 4, 1),
        box(62, 11, 4, 1), box(69, 13, 3, 1), box(66, 14, 2, 2),
        pygame.Rect(82 * TILE, 12 * TILE, 4 * TILE, 12),                     # plataformas finas da arena
        pygame.Rect(91 * TILE, 12 * TILE, 4 * TILE, 12),
    ]
    return dict(
        cols=cols, rows=rows, solids=solids,
        spawn=(3 * TILE, 16 * TILE - 40),
        spikes=[pygame.Rect(22 * TILE, 17 * TILE - 18, 4 * TILE, 18),
                pygame.Rect(48 * TILE, 17 * TILE - 18, 4 * TILE, 18)],
        benches=[pygame.Rect(6 * TILE, 16 * TILE - 36, 40, 36), pygame.Rect(72 * TILE, 16 * TILE - 36, 40, 36)],
        walkers=[12, 30, 40, 57, 64],
        flyers=[(12, 8), (33, 8), (41, 6), (60, 8), (70, 7)],
        gate=pygame.Rect(76 * TILE, TILE, TILE, 15 * TILE),
        trigger_x=80 * TILE,
        boss_x=92 * TILE, floor_y=16 * TILE,
    )


THEME_GLUT = dict(
    top=(30, 12, 18), bottom=(86, 40, 34), far=(62, 28, 30), near=(46, 20, 24),
    tile=(88, 54, 46), edge=(222, 156, 92), mote=(245, 195, 115),
)


def make_layers(world_w, theme, seed=7):
    rnd = random.Random(seed)
    layers = []
    for factor, color, kinds, hmin, hmax in (
            (0.25, theme["far"], ("col", "stal"), 120, 260),
            (0.55, theme["near"], ("stal", "mite"), 60, 200)):
        shapes, x = [], -100
        limit = world_w * factor + W + 200
        while x < limit:
            shapes.append((x, rnd.randint(30, 90), rnd.randint(hmin, hmax), rnd.choice(kinds)))
            x += rnd.randint(40, 140)
        layers.append((factor, color, shapes))
    return layers


# --------------------------------------------------------------------------
# Mundo (uma fase em andamento)
# --------------------------------------------------------------------------
class World:
    def __init__(self, ldef, checkpoint=None, boss_dead=False):
        self.ldef = ldef
        self.data = ldef["build"]()
        self.theme = ldef["theme"]
        self.solids = self.data["solids"]
        self.w, self.h = self.data["cols"] * TILE, self.data["rows"] * TILE
        sx, sy = checkpoint or self.data["spawn"]
        self.checkpoint = (sx, sy)
        self.player = Player(sx, sy)
        self.enemies = [Walker(c * TILE, 16 * TILE) for c in self.data["walkers"]]
        self.enemies += [Flyer(cx * TILE, cy * TILE) for cx, cy in self.data["flyers"]]
        self.boss_dead = boss_dead
        self.boss = None if boss_dead else ldef["boss"](self.data["boss_x"], self.data["floor_y"])
        self.projectiles = []
        self.particles = Particles()
        self.gate_on = False
        self.fruit = None
        self.fruit_taken = False
        self.toasts = []
        self.pull = 0.0
        self.near_bench = None
        self.t = 0.0
        self.color = SINS[ldef["sin"]][1]
        if boss_dead:
            self.fruit = Fruit(self.data["boss_x"] + 40, self.data["floor_y"] - 40, self.color)
        self.bg = make_bg(self.theme["top"], self.theme["bottom"])
        self.layers = make_layers(self.w, self.theme)
        rnd = random.Random(3)
        self.motes = [(rnd.uniform(0, W), rnd.uniform(40, H - 60), rnd.uniform(0.5, 1.5), rnd.uniform(0, 6))
                      for _ in range(45)]
        self.cam = [clamp(self.player.x - W / 2, 0, self.w - W), 0.0]

    def toast(self, text, secs=2.6):
        self.toasts.append([text, secs])

    def current_solids(self):
        return self.solids + ([self.data["gate"]] if self.gate_on else [])

    # ---- lógica ---------------------------------------------------------
    def update(self, dt, keys, pressed):
        self.t += dt
        p = self.player
        solids = self.current_solids()
        p.update(dt, keys, pressed, solids, self)
        b = self.boss

        # início da luta
        if b and b.state == "asleep" and p.rect.centerx > self.data["trigger_x"]:
            self.gate_on = True
            b.wake()
            FX.shake = 10
            self.toast(b.name)
            solids = self.current_solids()

        for e in self.enemies:
            e.update(dt, solids, p)
            if e.alive and e.rect.colliderect(p.rect):
                p.hurt(1, e.rect.centerx)
        self.enemies = [e for e in self.enemies if e.alive]

        if not b:
            self.pull = 0.0
        if b:
            b.update(dt, solids, p, self)
            if b.damaging and b.rect.inflate(-20, -14).colliderect(p.rect):
                p.hurt(1, b.rect.centerx)

        if p.atk_t > 0:
            self.resolve_attack()

        for pr in self.projectiles:
            pr.update(dt, solids)
            if not pr.dead and pr.rect.colliderect(p.rect):
                if p.hurt(1, pr.rect.centerx) and pr.kind == "spore":
                    pr.dead = True
            if pr.dead and pr.kind in ("spore", "food"):
                self.particles.burst(pr.x, pr.y, 6, (205, 190, 245) if pr.kind == "spore" else (240, 170, 70),
                                     110, 0.4, 4, 0)
        self.projectiles = [pr for pr in self.projectiles if not pr.dead]

        # espinhos
        for sp in self.data["spikes"]:
            if sp.colliderect(p.rect) and not p.dead:
                p.hurt(1, sp.centerx)
                p.respawn_safe()

        # bancos (checkpoint)
        self.near_bench = None
        for bn in self.data["benches"]:
            if bn.inflate(60, 60).colliderect(p.rect):
                self.near_bench = bn
        if self.near_bench and pygame.K_e in pressed and not p.dead:
            bn = self.near_bench
            p.hp = p.max_hp
            self.checkpoint = (bn.centerx - p.w / 2, bn.bottom - p.h)
            self.toast("Você descansou. Vida restaurada.")
            self.particles.burst(bn.centerx, bn.top, 18, (200, 235, 255), 140, 0.8, 4, -60)

        # morte do chefe -> fruta
        if b and not b.alive:
            self.boss_dead = True
            self.gate_on = False
            self.fruit = Fruit(b.rect.centerx, self.data["floor_y"] - 40, self.color)
            self.particles.burst(b.rect.centerx, b.rect.centery, 50, self.color, 320, 1.0, 6, 200)
            self.toast("Fruta da %s conquistada!" % SINS[self.ldef["sin"]][0], 3.5)
            FX.shake = 12
            self.boss = None

        if self.fruit:
            self.fruit.update(dt)
            if self.fruit.rect.colliderect(p.rect) and not p.dead:
                self.fruit_taken = True

        self.particles.update(dt)
        for t in self.toasts:
            t[1] -= dt
        self.toasts = [t for t in self.toasts if t[1] > 0]

        tx = clamp(p.rect.centerx - W / 2 + p.face * 60, 0, self.w - W)
        self.cam[0] += (tx - self.cam[0]) * min(1.0, dt * 6)

    def resolve_attack(self):
        p = self.player
        ar = p.attack_rect()
        dx, dy = p.atk_dir
        targets = list(self.enemies)
        if self.boss and self.boss.alive:
            targets.append(self.boss)
        for t in targets:
            if id(t) in p.atk_hits or not ar.colliderect(t.rect):
                continue
            p.atk_hits.add(id(t))
            if t.hurt(1, dx if dx else sign(t.rect.centerx - p.rect.centerx)):
                p.on_hit_landed(dx, dy)
                self.particles.burst(*ar.clip(t.rect).center, 8, (235, 235, 245), 200, 0.35, 4, 100)
        for pr in self.projectiles:
            if pr.breakable and id(pr) not in p.atk_hits and ar.colliderect(pr.rect):
                p.atk_hits.add(id(pr))
                pr.dead = True
                p.soul = min(99, p.soul + 4)
                if dy > 0:
                    p.vy = -560
                    p.air_dash = True
                    p.jumping = False

    # ---- desenho --------------------------------------------------------
    def draw(self, surf):
        off = (0, 0)
        if FX.shake > 0.5:
            off = (random.uniform(-1, 1) * FX.shake, random.uniform(-1, 1) * FX.shake)
        cam = (int(self.cam[0] - off[0]), int(self.cam[1] - off[1]))
        surf.blit(self.bg, (0, 0))

        for factor, color, shapes in self.layers:
            for x, ww, hh, kind in shapes:
                sx = x - cam[0] * factor
                if sx + ww < 0 or sx > W:
                    continue
                if kind == "col":
                    pygame.draw.rect(surf, color, (sx, 0, ww, H))
                elif kind == "stal":
                    pygame.draw.polygon(surf, color, [(sx, 0), (sx + ww, 0), (sx + ww / 2, hh)])
                else:
                    pygame.draw.polygon(surf, color, [(sx, H), (sx + ww, H), (sx + ww / 2, H - hh)])
        for x, y, spd, ph in self.motes:
            sx = (x - cam[0] * 0.9) % W
            pygame.draw.circle(surf, self.theme["mote"], (int(sx), int(y + math.sin(self.t * spd + ph) * 18)), 2)

        # chão e plataformas
        for s in self.solids:
            r = s.move(-cam[0], -cam[1])
            if r.right < 0 or r.left > W:
                continue
            pygame.draw.rect(surf, self.theme["tile"], r)
            pygame.draw.rect(surf, self.theme["edge"], (r.x, r.y, r.w, 4))
        # portão da arena
        if self.gate_on:
            r = self.data["gate"].move(-cam[0], -cam[1])
            pygame.draw.rect(surf, (90, 70, 140), r)
            for yy in range(r.top, r.bottom, 24):
                pygame.draw.line(surf, (190, 170, 240), (r.left, yy), (r.right, yy + 12), 2)
        # espinhos
        for sp in self.data["spikes"]:
            r = sp.move(-cam[0], -cam[1])
            for xx in range(r.left, r.right, 16):
                pygame.draw.polygon(surf, (190, 190, 205), [(xx, r.bottom), (xx + 8, r.top), (xx + 16, r.bottom)])
        # bancos
        for bn in self.data["benches"]:
            r = bn.move(-cam[0], -cam[1])
            pygame.draw.rect(surf, (90, 90, 110), (r.x, r.y + 14, r.w, 8))
            pygame.draw.rect(surf, (70, 70, 90), (r.x + 4, r.y + 22, 6, 14))
            pygame.draw.rect(surf, (70, 70, 90), (r.right - 10, r.y + 22, 6, 14))
            pygame.draw.rect(surf, (90, 90, 110), (r.x + 2, r.y, 6, 16))
            if bn is self.near_bench:
                draw_text(surf, "E", FONTS["small"], (255, 255, 255), (r.centerx, r.top - 18), center=True)

        if self.fruit:
            self.fruit.draw(surf, cam)
        for e in self.enemies:
            e.draw(surf, cam)
        if self.boss:
            self.boss.draw(surf, cam)
        self.player.draw(surf, cam)
        self.player.draw_slash(surf, cam)
        for pr in self.projectiles:
            pr.draw(surf, cam)
        self.particles.draw(surf, cam)
        self.draw_hud(surf)

    def draw_hud(self, surf):
        p = self.player
        # orbe de alma
        ox, oy, rad = 44, 46, 26
        pygame.draw.circle(surf, (12, 14, 24), (ox, oy), rad + 3)
        frac = p.soul / 99
        if frac > 0:
            h = int(rad * 2 * frac)
            surf.set_clip(pygame.Rect(ox - rad, oy + rad - h, rad * 2, h))
            pygame.draw.circle(surf, (190, 225, 250), (ox, oy), rad)
            surf.set_clip(None)
        pygame.draw.circle(surf, (225, 235, 245), (ox, oy), rad + 3, 2)
        # máscaras (vida)
        for i in range(p.max_hp):
            mx, my = 96 + i * 34, 42
            full = i < p.hp
            col = (240, 240, 246) if full else (50, 54, 70)
            rect = pygame.Rect(mx - 13, my - 14, 26, 32)
            pygame.draw.ellipse(surf, col, rect)
            pygame.draw.ellipse(surf, (190, 190, 205), rect, 2)
            if full:
                pygame.draw.ellipse(surf, (16, 16, 24), (mx - 9, my - 2, 7, 11))
                pygame.draw.ellipse(surf, (16, 16, 24), (mx + 2, my - 2, 7, 11))
        # frutas
        game_fruits = getattr(self, "fruits_ref", [False] * 7)
        for i, (name, col) in enumerate(SINS):
            fx, fy = W - 30 - (6 - i) * 30, 36
            got = game_fruits[i]
            pygame.draw.circle(surf, col if got else (30, 32, 44), (fx, fy), 11)
            pygame.draw.circle(surf, (225, 225, 235) if got else (90, 92, 110), (fx, fy), 11, 2)
        if self.boss and self.boss.state not in ("asleep",) and self.boss.alive:
            self.boss.draw_bar(surf)
        for i, (text, secs) in enumerate(self.toasts[-3:]):
            a = clamp(secs / 0.6, 0, 1)
            col = mix((20, 20, 30), (240, 240, 250), a)
            draw_text(surf, text, FONTS["mid"], col, (W // 2, 110 + i * 32), center=True, shadow=a > 0.5)


# --------------------------------------------------------------------------
# Diálogos (Rei Pálido)
# --------------------------------------------------------------------------
INTRO_LINES = [
    ("Rei Pálido", "Cavaleiro. Aproxime-se. O reino adoece, e você é o único vaso vazio o bastante para curá-lo."),
    ("Rei Pálido", "Sete frutas brotaram das raízes dos nossos pecados: Preguiça, Gula, Inveja, Ganância, Luxúria, Ira e Orgulho."),
    ("Rei Pálido", "Cada fruta é guardada por uma criatura que se alimentou dela. Derrote-a e traga a fruta até mim."),
    ("Rei Pálido", "Não hesite. Não pergunte. Apenas traga. É para o bem de todos."),
    ("Rei Pálido", "Comece pelas Cavernas Sonolentas. A Preguiça espera por você."),
]

AFTER_SLOTH = [
    ("", "Você entrega a Fruta da Preguiça ao Rei Pálido."),
    ("Rei Pálido", "Excelente. Posso sentir o peso dela... tão doce, tão quieta."),
    ("Rei Pálido", "Restam seis. O tempo do reino está se esgotando, Cavaleiro."),
    ("", "Por um instante, a luz nos olhos do Rei parece mais fome do que cura."),
    ("Rei Pálido", "A próxima fruta está no Salão do Banquete. A Gula já devorou metade do reino."),
]

AFTER_GLUTTON = [
    ("", "Você entrega a Fruta da Gula ao Rei Pálido."),
    ("Rei Pálido", "Mais uma... e eu quase consigo sentir o gosto."),
    ("", "O Rei gira a fruta nas mãos. A cor dela parece apagar, como se algo a bebesse aos poucos."),
    ("Rei Pálido", "Cinco restam. Não perca tempo com perguntas, Cavaleiro."),
    ("Rei Pálido", "A Inveja espera nos Jardins de Espelhos."),
]


def draw_king(surf, cx, base_y, t, corr):
    bob = math.sin(t * 1.5) * 6
    pale = (236, 236, 244)
    halo = mix((120, 120, 175), (170, 40, 90), corr)
    s = pygame.Surface((440, 440), pygame.SRCALPHA)
    pygame.draw.circle(s, (*halo, 60), (220, 220), 210)
    pygame.draw.circle(s, (*halo, 50), (220, 220), 140)
    surf.blit(s, (cx - 220, base_y - 600 + bob))
    pygame.draw.polygon(surf, pale, [(cx - 120, base_y), (cx - 50, base_y - 330 + bob),
                                     (cx + 50, base_y - 330 + bob), (cx + 120, base_y)])
    pygame.draw.polygon(surf, (205, 205, 222), [(cx, base_y), (cx + 50, base_y - 330 + bob), (cx + 120, base_y)])
    hc = (cx, int(base_y - 375 + bob))
    pygame.draw.circle(surf, pale, hc, 48)
    for k in (-34, -12, 12, 34):
        pygame.draw.polygon(surf, pale, [(cx + k - 9, hc[1] - 40), (cx + k, hc[1] - 80 + abs(k) // 3),
                                         (cx + k + 9, hc[1] - 40)])
    eye = mix((30, 30, 50), (255, 60, 90), corr)
    for side in (-1, 1):
        pygame.draw.ellipse(surf, (14, 14, 24), (cx + side * 20 - 11, hc[1] - 8, 22, 30))
        pygame.draw.circle(surf, eye, (cx + side * 20, hc[1] + 8), 5)


class Dialog:
    def __init__(self, lines, corruption=0.0):
        self.lines, self.corr = lines, corruption
        self.i, self.shown, self.t, self.done = 0, 0.0, 0.0, False

    def update(self, dt, pressed):
        self.t += dt
        text = self.lines[self.i][1]
        self.shown = min(len(text), self.shown + 48 * dt)
        if pressed & CONFIRM_KEYS:
            if self.shown < len(text):
                self.shown = len(text)
            else:
                self.i += 1
                self.shown = 0.0
                if self.i >= len(self.lines):
                    self.done = True
                    self.i = len(self.lines) - 1

    def draw(self, surf):
        surf.blit(make_bg((6, 6, 14), mix((30, 28, 54), (60, 20, 40), self.corr)), (0, 0))
        speaker, text = self.lines[self.i]
        if speaker:
            draw_king(surf, W // 2, H - 30, self.t, self.corr)
        box_r = pygame.Rect(60, H - 180, W - 120, 150)
        s = pygame.Surface(box_r.size, pygame.SRCALPHA)
        s.fill((8, 8, 16, 225))
        surf.blit(s, box_r.topleft)
        pygame.draw.rect(surf, (200, 200, 220), box_r, 2)
        y = box_r.y + 14
        if speaker:
            draw_text(surf, speaker, FONTS["mid"], (240, 220, 160), (box_r.x + 20, y))
            y += 36
        shown = text[:int(self.shown)]
        for ln in wrap_text(shown, FONTS["mid"], box_r.w - 40):
            draw_text(surf, ln, FONTS["mid"], (235, 235, 245) if speaker else (190, 200, 220), (box_r.x + 20, y),
                      shadow=False)
            y += 30
        if self.shown >= len(text):
            draw_text(surf, "ENTER", FONTS["small"], (160, 160, 185),
                      (box_r.right - 70, box_r.bottom - 26), shadow=False)


# --------------------------------------------------------------------------
# Lista de fases
# --------------------------------------------------------------------------
LEVELS = [
    dict(name="Cavernas Sonolentas", sin=0, build=build_sloth_level, boss=Sloth, theme=THEME_SLOTH,
         after_lines=AFTER_SLOTH),
    dict(name="Salão do Banquete", sin=1, build=build_gluttony_level, boss=Glutton, theme=THEME_GLUT,
         after_lines=AFTER_GLUTTON),
    # próximas fases: Inveja, Ganância, Luxúria, Ira, Orgulho (+ luta final contra o Rei Pálido)
]


# --------------------------------------------------------------------------
# Jogo (máquina de estados)
# --------------------------------------------------------------------------
class Game:
    def __init__(self, screen):
        self.screen = screen
        self.state = "menu"
        self.fruits = [False] * 7
        self.level_idx = 0
        self.world = None
        self.dialog = None
        self.after_dialog = None
        self.timer = 0.0
        self.t = 0.0
        self.menu_bg = make_bg((8, 8, 18), (38, 30, 62))

    # ---- fluxo ----------------------------------------------------------
    def new_game(self):
        self.fruits = [False] * 7
        self.level_idx = 0
        self.dialog = Dialog(INTRO_LINES, 0.0)
        self.after_dialog = self.start_level
        self.state = "dialog"

    def start_level(self):
        ldef = LEVELS[self.level_idx]
        self.world = World(ldef)
        self.world.fruits_ref = self.fruits
        self.world.toast(ldef["name"], 3.0)
        self.state = "play"

    def respawn(self):
        w = self.world
        self.world = World(w.ldef, checkpoint=w.checkpoint, boss_dead=w.boss_dead)
        self.world.fruits_ref = self.fruits
        self.state = "play"

    def finish_level(self):
        ldef = self.world.ldef
        self.fruits[ldef["sin"]] = True
        self.level_idx += 1
        self.dialog = Dialog(ldef["after_lines"], 0.25 * self.level_idx)
        self.after_dialog = self.start_level if self.level_idx < len(LEVELS) else self.to_tbc
        self.state = "dialog"

    def to_tbc(self):
        self.state = "tbc"

    # ---- loop -----------------------------------------------------------
    def update(self, dt, keys, pressed):
        self.t += dt
        FX.shake *= 0.88 ** (dt * 60)
        if FX.shake < 0.3:
            FX.shake = 0.0
        st = self.state
        if st == "menu":
            if pressed & CONFIRM_KEYS:
                self.new_game()
            if pygame.K_ESCAPE in pressed:
                pygame.quit()
                sys.exit()
        elif st == "dialog":
            self.dialog.update(dt, pressed)
            if self.dialog.done:
                self.after_dialog()
        elif st == "play":
            if pygame.K_ESCAPE in pressed:
                self.state = "pause"
                return
            if FX.hitstop > 0:
                FX.hitstop -= dt
            else:
                self.world.update(dt, keys, pressed)
            if self.world.player.dead:
                self.state, self.timer = "dead", 2.0
            elif self.world.fruit_taken:
                self.finish_level()
        elif st == "dead":
            self.timer -= dt
            self.world.particles.update(dt)
            if self.timer <= 0:
                self.respawn()
        elif st == "pause":
            if pygame.K_ESCAPE in pressed:
                self.state = "play"
            elif pygame.K_q in pressed:
                self.state = "menu"
        elif st == "tbc":
            if pressed & CONFIRM_KEYS:
                self.state = "menu"

    def draw(self):
        s, st = self.screen, self.state
        if st == "menu":
            s.blit(self.menu_bg, (0, 0))
            draw_king(s, W - 220, H + 60, self.t, 0.0)
            draw_text(s, "OS SETE PECADOS", FONTS["title"], (240, 240, 250), (W // 2 - 120, 120), center=True)
            draw_text(s, "A missão do Cavaleiro", FONTS["mid"], (190, 190, 215), (W // 2 - 120, 175), center=True)
            blink = 0.5 + 0.5 * math.sin(self.t * 3)
            draw_text(s, "Pressione ENTER para começar", FONTS["mid"], mix((90, 90, 110), (255, 255, 255), blink),
                      (W // 2 - 120, 250), center=True)
            lines = ["← → / A D  mover        Espaço / Z  pular (segure = mais alto)",
                     "X / J  atacar (↑ cima, ↓ no ar = quica)        C / Shift  dash",
                     "F (segurar)  curar (33 de alma)        E  descansar no banco        Esc  pausa"]
            for i, ln in enumerate(lines):
                draw_text(s, ln, FONTS["small"], (170, 175, 200), (40, H - 100 + i * 24), shadow=False)
        elif st == "dialog":
            self.dialog.draw(s)
        elif st in ("play", "dead", "pause"):
            self.world.draw(s)
            if st == "dead":
                a = int(255 * clamp(1 - self.timer / 1.2, 0, 1) * 0.85)
                ov = pygame.Surface((W, H), pygame.SRCALPHA)
                ov.fill((0, 0, 0, a))
                s.blit(ov, (0, 0))
                draw_text(s, "VOCÊ CAIU...", FONTS["big"], (235, 235, 245), (W // 2, H // 2), center=True)
            if st == "pause":
                ov = pygame.Surface((W, H), pygame.SRCALPHA)
                ov.fill((0, 0, 0, 150))
                s.blit(ov, (0, 0))
                draw_text(s, "PAUSADO", FONTS["big"], (240, 240, 250), (W // 2, H // 2 - 20), center=True)
                draw_text(s, "Esc  continuar        Q  voltar ao menu", FONTS["small"], (190, 190, 210),
                          (W // 2, H // 2 + 30), center=True)
        elif st == "tbc":
            s.blit(self.menu_bg, (0, 0))
            done = self.level_idx
            name, col = SINS[done - 1]
            draw_text(s, "FASE %d CONCLUÍDA" % done, FONTS["big"], (240, 240, 250), (W // 2, 170), center=True)
            pygame.draw.circle(s, col, (W // 2, 250), 22)
            pygame.draw.circle(s, (255, 255, 255), (W // 2, 250), 22, 2)
            draw_text(s, "Fruta da %s entregue ao Rei Pálido." % name, FONTS["mid"], (210, 210, 230),
                      (W // 2, 310), center=True)
            rest = ", ".join(n for n, _ in SINS[done:])
            draw_text(s, "Próximas fases em desenvolvimento: " + rest + ".",
                      FONTS["small"], (170, 175, 200), (W // 2, 350), center=True)
            draw_text(s, "ENTER para voltar ao menu", FONTS["small"], (150, 150, 175), (W // 2, 420), center=True)


# --------------------------------------------------------------------------
def init_fonts():
    FONTS["small"] = pygame.font.Font(None, 22)
    FONTS["mid"] = pygame.font.Font(None, 30)
    FONTS["big"] = pygame.font.Font(None, 48)
    FONTS["title"] = pygame.font.Font(None, 80)


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Os Sete Pecados - O Cavaleiro")
    init_fonts()
    clock = pygame.time.Clock()
    game = Game(screen)
    while True:
        dt = min(clock.tick(FPS) / 1000.0, 1 / 30)
        pressed = set()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                pressed.add(e.key)
        game.update(dt, pygame.key.get_pressed(), pressed)
        game.draw()
        pygame.display.flip()


if __name__ == "__main__":
    main()
