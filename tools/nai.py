#!/usr/bin/env python3
"""NovelAI 이미지 생성(에셋용). 클라우드 세션에서는 네트워크 프록시가 Authorization 헤더를 넣고,
내 PC에서 돌릴 때는 환경 변수 NAI_TOKEN(pst-로 시작하는 Persistent API Token)을 쓴다.

python3 tools/nai.py OUT.png "장면 프롬프트" [--char "인물 프롬프트" …] [--cast 인물id …] [--at B3 …] [--w 832 --h 1216 --seed N --model MODEL]

프롬프트 칸 두 갈래(2026.12.04 주인님 지정 — NAI의 캐릭터 프롬프트 칸을 따로 쓴다):
 · 프롬프트 칸(base_caption) = 수위 + 작화·작풍(tools/nai-style.json style 또는 주문의 style) + 장면(인원수 태그·구도·배경·조명·카메라)
 · 캐릭터 칸(char_captions · characterPrompts) = 인물마다 외형(nai-log.json looks) + 의상 + 그 인물의 표정·자세·동작
 인물 외형을 프롬프트 칸에 섞지 않는다(머리색·옷이 다른 인물로 번진다). 작화 태그(artist:·품질)는 캐릭터 칸에 넣지 않는다.
네거티브도 같다: 공통 네거티브는 프롬프트 칸, 인물만의 네거티브는 그 인물의 uc."""
import argparse, io, json, os, random, re, subprocess, sys, time, zipfile
from pathlib import Path

STYLE = json.loads((Path(__file__).with_name("nai-style.json")).read_text(encoding="utf-8"))
RULES = json.loads((Path(__file__).with_name("nai-rules.json")).read_text(encoding="utf-8"))


def sanitize_prompt(text, cast=None):
    """tools/nai-rules.json 설정에 따라 프롬프트에서 금지된 나이·비표준 표현을 제거하고,
    단부루 정식 태그로 치환하며, 인물(cast)의 스리사이즈 기준 5단계 가슴 크기 태그를 강제 동기화한다."""
    if not text:
        return text
    s = text
    for pat in RULES.get("forbidden_patterns", []):
        s = re.sub(pat + r",?\s*", "", s, flags=re.IGNORECASE)
    for bad, good in RULES.get("tag_replacements", {}).items():
        s = re.sub(r"\b" + re.escape(bad) + r"\b", good, s, flags=re.IGNORECASE)
    bmap = RULES.get("character_breast_map", {})
    loli_set = set(RULES.get("loli_characters", []))
    cid = cast if isinstance(cast, str) else (cast[0] if isinstance(cast, list) and len(cast) == 1 else None)
    if cid:
        parts = re.split(r"(-?\d+(?:\.\d+)?::[^:]+::)", s)
        if cid in loli_set:
            has_loli = any(re.search(r"\bloli\b", parts[idx], flags=re.IGNORECASE) for idx in range(0, len(parts), 2))
            if not has_loli:
                parts[0] = f"loli, {parts[0]}"
        else:
            for idx in range(0, len(parts), 2):
                parts[idx] = re.sub(r"\bloli\b,?\s*", "", parts[idx], flags=re.IGNORECASE)
        s = "".join(parts)
    if cid and cid in bmap:
        tier = bmap[cid]
        # 네거티브 가중치 블록(-3::...::) 바깥의 가슴 크기 태그를 해당 캐릭터의 구간 태그로 통일하고, 없으면 앞에 붙인다
        parts = re.split(r"(-?\d+(?:\.\d+)?::[^:]+::)", s)
        has_tier = False
        for idx in range(0, len(parts), 2):
            if re.search(r"\b(flat chest|small breasts|medium breasts|large breasts|huge breasts)\b", parts[idx]):
                parts[idx] = re.sub(r"\b(flat chest,?\s*small breasts|flat chest|small breasts|medium breasts|large breasts|huge breasts)\b", tier, parts[idx])
                has_tier = True
        s = "".join(parts)
        if not has_tier:
            s = f"{tier}, {s}"
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r",\s+", ", ", s).strip().strip(",").strip()
    return s


MEDIUM_UC = (
    "lowres, artistic error, film grain, scan artifacts, worst quality, bad quality, "
    "jpeg artifacts, very displeasing, chromatic aberration, dithering, halftone, "
    "screentone, multiple views, logo, too many watermarks, negative space, blank page"
)
SFW_GUARD_UC = "nsfw, explicit, nude, nipples, pussy, uncensored, underwear only, wardrobe malfunction"
SENS_GUARD_UC = "nsfw, explicit, nude, nipples, pussy, uncensored"
_NSFW_RE = re.compile(
    r"\b(nsfw|explicit|nude|completely nude|naked|topless|bottomless|nipples|areolae|pussy|penis|sex|vaginal|oral|fellatio|paizuri|anal|cum|uncensored)\b",
    re.IGNORECASE,
)
_SENS_RE = re.compile(
    r"\b(sensitive|ecchi|torn clothes|damaged clothes|damaged armor|cracked armor|shattered armor|bikini|lingerie|underwear|panties|bra|cleavage|sideboob|underboob)\b",
    re.IGNORECASE,
)


def _strip_neg_weights(s):
    return re.sub(r"-\d+(?:\.\d+)?::[^:]+::", "", s or "")


def resolve_rating(prompt, chars=None, rating=None, nsfw=None, item_id=None):
    """3단 수위 유동화: 'sfw'(평상복·갑주·배경) / 'sensitive'(반파·수영복·속옷·과충전) / 'nsfw'(전라·노출·HCG).
    - rating('sfw'|'sensitive'|'nsfw') 또는 nsfw(True|False) 명시 시 최우선 적용.
    - 생략 시 item_id 접미사(_nude, cg_h_, _h1, cg_sp05_, cg_sp06_, _dmg 등)와 양수 프롬프트 태그로 자동 판별."""
    if rating in ("sfw", "sensitive", "nsfw"):
        return rating
    if nsfw is True:
        return "nsfw"
    if nsfw is False:
        return "sfw"
    iid = (item_id or "").lower()
    pos = " , ".join([_strip_neg_weights(prompt)] + [_strip_neg_weights(c.get("prompt", "")) for c in (chars or [])])
    if re.search(r"(_nude$|^cg_h_|_h\d+$|^cg_sp05_|^cg_sp06_|_d3$|_b[456]$|_t3$)", iid) or _NSFW_RE.search(pos):
        return "nsfw"
    if re.search(r"(_dmg$|_tamed$|_overcharge$|_d[12]$|_b[123]$|_g[123]$|_t[12]$)", iid) or _SENS_RE.search(pos):
        return "sensitive"
    return "sfw"


def rating_prefix(mode):
    return "nsfw, " if mode == "nsfw" else ("sensitive, " if mode == "sensitive" else "general, ")


def rating_uc(mode):
    if mode == "nsfw":
        return MEDIUM_UC
    if mode == "sensitive":
        return f"{SENS_GUARD_UC}, {MEDIUM_UC}"
    return f"{SFW_GUARD_UC}, {MEDIUM_UC}"


def split_tags(s):
    """쉼표로 태그를 나눈다 — 가중치 블록(1.5::a, b::)·{…}·[…] 안의 쉼표는 나누지 않는다."""
    out, cur, depth, w = [], "", 0, False
    i = 0
    while i < len(s or ""):
        ch = s[i]
        if s.startswith("::", i):
            w = not w; cur += "::"; i += 2; continue
        if ch in "{[(": depth += 1
        elif ch in "}])": depth = max(0, depth - 1)
        if ch == "," and depth == 0 and not w:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip(): out.append(cur.strip())
    return [t for t in out if t]


def dedupe(s):
    """같은 태그가 두 번 들어가면 처음 것만 남긴다."""
    seen, out = set(), []
    for t in split_tags(s):
        k = t.lower()
        if k not in seen:
            seen.add(k); out.append(t)
    return ", ".join(out)


_LOG = None
_COUNT_TAG = re.compile(r"^(solo|solo focus|multiple (girls|boys)|\d+\+?(girls|boys|others))$", re.IGNORECASE)   # 인원수는 프롬프트 칸이 센다
_GENDER_TAG = re.compile(r"^(?:1|one\s+)?(girl|boy|other)$", re.IGNORECASE)


def cast_gender(cast):
    """nai-log.json 인물의 gender 칸(girl·boy·other). 없으면 None."""
    global _LOG
    if not cast:
        return None
    if _LOG is None:
        _LOG = json.loads((Path(__file__).with_name("nai-log.json")).read_text(encoding="utf-8"))
    e = _LOG.get(cast)
    return e.get("gender") if isinstance(e, dict) else None


def lead_gender(prompt, gender=None):
    """캐릭터 칸 맨 앞 태그를 성별 낱말로 — NAI는 캐릭터 프롬프트의 첫 태그로 인물을 가른다
    (girl = 여캐, boy = 남캐, 그 밖 = other). 칸 어디에 있든 girl/1girl/boy/1boy를 걷어 내고 하나만 맨 앞에 둔다.
    solo·2girls 같은 인원수 태그도 걷어 낸다(인원수는 프롬프트 칸 몫). gender를 주지 않으면 칸 안의 태그로 판단하고, 둘 다 없으면 손대지 않는다(= other)."""
    tags = split_tags(prompt)
    found = [m.group(1).lower() for t in tags if (m := _GENDER_TAG.match(t))]
    g = (gender or (found[0] if found else "")).lower()
    if g not in ("girl", "boy", "other"):
        return prompt
    rest = [t for t in tags if not _GENDER_TAG.match(t) and not _COUNT_TAG.match(t)]
    return ", ".join(([g] if g != "other" else []) + rest)


# 캐릭터 위치(NAI 캐릭터 칸의 Position) — 두 방식을 주문마다 고른다:
#  · AI's choice(use_coords false): 위치를 적지 않으면 이것. NAI가 장면 글을 읽고 알아서 놓는다.
#    껴안기·업기·겹쳐 앉기처럼 몸이 얽히는 장면, 인물 하나, 배치가 상관없는 그림에 낫다.
#  · 좌표(use_coords true): 칸마다 at(격자 칸 "A1"~"E5" 또는 낱말 left·center·right·top·bottom, "left top" 등) 또는 x·y.
#    누가 왼쪽·오른쪽인지가 중요한 대치·나란히 서기, 타이틀처럼 빈자리를 남겨야 하는 구도, 앞뒤(위아래)로 나눌 때.
#  NAI의 좌표 켜기는 그림 하나에 하나뿐이라, 한 인물이라도 위치를 적으면 모두 좌표로 간다(안 적은 인물은 가운데) — 섞지 않는다.
GRID = (0.1, 0.3, 0.5, 0.7, 0.9)   # 5×5 격자 칸 가운데(웹 화면의 A~E 열 · 1~5 행)
_WORD = {"left": ("x", 0.1), "right": ("x", 0.9), "center": (None, 0.5), "middle": (None, 0.5), "top": ("y", 0.1), "bottom": ("y", 0.9),
         "center-left": ("x", 0.3), "center-right": ("x", 0.7), "upper": ("y", 0.3), "lower": ("y", 0.7)}


def snap(v):
    return min(GRID, key=lambda g: abs(g - float(v)))


def parse_at(at):
    """at → {"x", "y"}. "B3"(열 A~E = 왼→오, 행 1~5 = 위→아래) 또는 낱말 조합("left", "right bottom", "center-left"). 모르면 ValueError."""
    a = str(at).strip().lower()
    m = re.fullmatch(r"([a-e])([1-5])", a)
    if m:
        return {"x": GRID["abcde".index(m.group(1))], "y": GRID[int(m.group(2)) - 1]}
    xy = {"x": 0.5, "y": 0.5}
    for w in a.replace(",", " ").split():
        if w not in _WORD:
            raise ValueError(f"모르는 위치 '{at}' — A1~E5 또는 left·center·right·top·bottom·center-left·center-right·upper·lower")
        axis, v = _WORD[w]
        if axis: xy[axis] = v
    return xy


def char_pos(c):
    """캐릭터 칸 하나의 위치 — 적었으면 격자에 맞춘 {"x","y"}, 안 적었으면 None(AI's choice)."""
    if c.get("at") is not None:
        return parse_at(c["at"])
    if "x" in c or "y" in c:
        return {"x": snap(c.get("x", 0.5)), "y": snap(c.get("y", 0.5))}
    return None


def char_params(chars):
    """인물 목록 → NAI 캐릭터 칸 필드(v4_prompt·v4_negative_prompt의 char_captions + characterPrompts).
    characterPrompts는 웹 화면의 「캐릭터 프롬프트」 칸 그 자체 — 모델과 상관없이 늘 보낸다(그래야 그림 메타데이터를 NAI에 끌어 넣었을 때도 칸이 나뉘어 보인다)."""
    chars = [dict(c, prompt=lead_gender(c.get("prompt", ""), c.get("gender") or cast_gender(c.get("cast")))) for c in (chars or [])]
    coords = any(char_pos(c) for c in chars)   # 하나라도 적었으면 좌표, 아니면 AI's choice
    xy = lambda c: (char_pos(c) if coords else None) or {"x": 0.5, "y": 0.5}
    return {
        "pos": [{"char_caption": c["prompt"], "centers": [xy(c)]} for c in chars],
        "neg": [{"char_caption": c.get("uc", ""), "centers": [xy(c)]} for c in chars],
        "coords": coords,
        "list": [{"prompt": c["prompt"], "uc": c.get("uc", ""), "center": xy(c), "enabled": True} for c in chars],
    }


def caption_params(base, neg, chars):
    """프롬프트 칸 + 캐릭터 칸을 한 번에 — generate·인페인트가 같이 쓴다."""
    cp = char_params(chars)
    out = {
        "negative_prompt": neg,
        "v4_prompt": {"caption": {"base_caption": base, "char_captions": cp["pos"]}, "use_coords": cp["coords"], "use_order": True, "legacy_uc": False},
        "v4_negative_prompt": {"caption": {"base_caption": neg, "char_captions": cp["neg"]}, "use_coords": False, "use_order": False, "legacy_uc": False},
    }
    if cp["list"]:
        out["characterPrompts"] = cp["list"]
    return out


def generate(prompt, w, h, seed, model, init=None, strength=0.6, noise=0.1, negative="", chars=None, style=None, rating=None, nsfw=None, item_id=None, steps_override=None):
    """chars: [{"prompt": 인물 프롬프트, "uc": 인물 네거티브, "at": "B3"|"left"… 또는 "x"/"y"}] — NAI 멀티 캐릭터 프롬프트.
    인물마다 따로 적어서 머리색·옷이 서로 섞이지 않게 한다. 위치를 안 적으면 AI's choice(char_params 위 설명).
    동작은 source#/target#/mutual# 태그(예: source#carrying, target#carrying)로 누가 누구에게 하는지 적는다."""
    prompt = sanitize_prompt(prompt)
    # 캐릭터 칸: 인원수 대신 성별 낱말을 맨 앞에(1girl → girl, char_params의 lead_gender) — 인원수는 프롬프트 칸이 센다
    chars = [dict(c, prompt=dedupe(sanitize_prompt(c.get("prompt", ""), c.get("cast")))) for c in (chars or [])]
    mode = resolve_rating(prompt, chars, rating=rating, nsfw=nsfw, item_id=item_id)
    if style:
        full = f"{style}, {prompt}"
    else:
        full = f"{rating_prefix(mode)}{STYLE['style']}, {prompt}"
    is_v5 = model.startswith("nai-diffusion-5")
    is_medium = model.startswith("nai-diffusion-5-full-medium")
    if is_medium:
        base_uc = rating_uc(mode)
        neg = base_uc + (", " + negative if negative else "")
        steps = 14
        sampler = "k_euler_ancestral"
    else:
        extra_sf = "" if mode == "nsfw" else (f"{SENS_GUARD_UC}, " if mode == "sensitive" else f"{SFW_GUARD_UC}, ")
        neg = extra_sf + STYLE["negative"] + (", " + negative if negative else "")
        steps = STYLE["steps"]
        sampler = STYLE["sampler"]
    if steps_override:   # 주문의 steps(주인님이 그림마다 더 들이기로 한 것 — 예: 컷인 23스텝)가 기본값을 이긴다
        steps = int(steps_override)
    params = {
        "params_version": 4 if is_v5 else 3, "width": w, "height": h, "scale": STYLE["scale"], "sampler": sampler,
        "steps": steps, "n_samples": 1, "seed": seed, "ucPreset": 2 if is_medium else 3, "qualityToggle": STYLE.get("quality", True),
        "noise_schedule": "karras",
        **caption_params(full, neg, chars),
    }
    if is_v5:
        params["cfg_rescale"] = 0.0
        params["legacy_uc"] = False
        params["add_original_image"] = True
    action = "generate"
    if init:  # i2i: 기존 그림을 바탕으로 다시 그린다(strength가 클수록 많이 바뀜)
        import base64
        from PIL import Image
        buf = io.BytesIO(); Image.open(init).convert("RGBA").resize((w, h)).save(buf, "PNG")
        params.update({"image": base64.b64encode(buf.getvalue()).decode(), "strength": strength, "noise": noise, "extra_noise_seed": seed})
        action = "img2img"
    body = json.dumps({"input": full, "model": model, "action": action, "parameters": params})
    # 같은 계정으로 다른 생성(웹·다른 PC)이 돌고 있으면 429 "Concurrent generation is locked" — 기다렸다 다시 한다.
    for attempt in range(12):
        r = subprocess.run(["curl", "-sS", "-X", "POST", "https://image.novelai.net/ai/generate-image",
                            "-H", "Content-Type: application/json", "--data-binary", "@-", "-w", "\n%{http_code}"]
                           + (["-H", "Authorization: Bearer " + os.environ["NAI_TOKEN"]] if os.environ.get("NAI_TOKEN") else []),
                           input=body.encode(), capture_output=True, timeout=240)
        data, _, code = r.stdout.rpartition(b"\n")
        if code != b"429":
            break
        time.sleep(min(10 * (attempt + 1), 60))
    if code != b"200":
        sys.exit(f"HTTP {code.decode()}: {data[:400].decode(errors='replace')}")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.read(z.namelist()[0])
    except zipfile.BadZipFile:
        # 200인데 zip이 아닌 응답(검열·일시 오류) — 이 한 장만 실패로 넘긴다
        sys.exit(f"zip 아닌 응답: {data[:300].decode(errors='replace')}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("prompt")
    ap.add_argument("--w", type=int, default=832); ap.add_argument("--h", type=int, default=1216)
    ap.add_argument("--seed", type=int, default=None); ap.add_argument("--model", default=STYLE["model"])
    ap.add_argument("--init", default=None, help="i2i 바탕 그림"); ap.add_argument("--strength", type=float, default=0.6)
    ap.add_argument("--char", action="append", default=[], help="캐릭터 칸 하나(여러 번 쓰면 인물 여럿)")
    ap.add_argument("--cast", action="append", default=[], help="tools/nai-log.json 인물 id — 외형을 캐릭터 칸에 넣는다(--char와 순서대로 짝)")
    ap.add_argument("--at", action="append", default=[], help="인물 위치(순서대로, A1~E5·left·right…) — 안 쓰면 AI's choice, 쓰면 인물 모두에")
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else random.randint(1, 2**32 - 1)
    LOG = json.loads((Path(__file__).with_name("nai-log.json")).read_text(encoding="utf-8"))
    n = max(len(a.char), len(a.cast))
    chars = []
    for i in range(n):
        cid = a.cast[i] if i < len(a.cast) else None
        e = LOG.get(cid, {}) if cid else {}
        looks = e.get("looks", "") if isinstance(e, dict) else str(e)
        chars.append({"cast": cid, "prompt": ", ".join(x for x in (looks, a.char[i] if i < len(a.char) else "") if x)})
        if a.at:
            if len(a.at) != n: sys.exit("--at은 인물 수만큼(좌표는 섞지 않는다)")
            chars[-1]["at"] = a.at[i]
    png = generate(a.prompt, a.w, a.h, seed, a.model, init=a.init, strength=a.strength, chars=chars)
    Path(a.out).write_bytes(png)
    print(f"{a.out} seed={seed}")
