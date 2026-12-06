#!/usr/bin/env python3
"""tools/nai-assets.json 의 에셋을 한꺼번에 생성한다(이미 있는 파일은 조용히 건너뛰고 끝에 개수만 알린다).

NAI_TOKEN=pst-... python3 tools/nai_batch.py            # 전부
NAI_TOKEN=pst-... python3 tools/nai_batch.py bg_lecture_room cg_ch01_dolmen   # 골라서
NAI_TOKEN=pst-... python3 tools/nai_batch.py @reorder_v5_multi                # 묶음 이름으로
원본 PNG는 assets/gen/, 게임용 WebP는 assets/ 에 둔다(Pillow가 없으면 PNG만).

주문(items[]) — 프롬프트 칸과 캐릭터 칸을 나눠 적는다(2026.12.04 주인님 지정, 자세히는 tools/nai.py 머리말):
  prompt : 프롬프트 칸 = 장면만(인원수 태그 1girl·2girls·solo, 구도, 배경, 조명, 카메라). 인물 외형·옷은 넣지 않는다
  style  : (선택) 작화·작풍을 이 주문만 바꿀 때. 없으면 tools/nai-style.json style
  cast   : 인물 id(하나 또는 목록, tools/nai-log.json) — 그 외형(+outfit)이 인물마다 캐릭터 칸 하나로 들어간다
  outfit : (선택) nai-log.json outfits의 키
  char   : (선택) cast 인물의 캐릭터 칸에 더할 표정·자세·동작(인물이 여럿이면 목록으로 인물 순서대로)
  pos    : (선택, cast와 함께) 인물 위치 — 없거나 "ai"면 AI's choice, "spread"면 가로로 고르게, 목록이면 인물 순서대로 at 값(["B3", "D3"])
  chars  : (cast 대신, 인물 네거티브까지 손으로) [{cast?, outfit?, prompt, uc?, at?, gender?}] — prompt는 외형 뒤에 붙는다,
           at = 격자 칸 "A1"~"E5"(열 A~E 왼→오, 행 1~5 위→아래) 또는 left·center·right·top·bottom 조합, gender(girl·boy·other)로 첫 태그
  위치 고르기(주문을 쓰는 쪽이 그림마다 판단 — nai.py char_params 위 설명):
   · AI's choice(기본) — 껴안기·업기·겹쳐 앉기처럼 몸이 얽히는 장면, 인물 하나, 배치가 상관없는 그림. NAI가 장면 글대로 놓는 편이 자연스럽다.
     이때는 프롬프트 칸 장면 글에 관계를 적는다(「she is hugging him from behind」, source#/target# 태그).
   · 좌표 — 누가 왼쪽·오른쪽인지가 뜻이 있는 대치·나란히 서기·대화 구도, 타이틀처럼 빈자리를 남겨야 하는 그림, 앞뒤(위아래)로 나눌 때.
     좌표는 그림 하나에 켜고 끄는 것이라 인물 하나에만 적으면 나머지는 가운데로 간다 — 쓰면 모두 적는다(lint가 본다).
   · 뽑아 보고 인물이 뒤섞이거나 자리가 어색하면 다른 방식으로 바꿔 다시(같은 seed로 비교).
  사람이 없는 그림(배경·UI·맵 장치)은 cast·chars 없이 prompt만.
  effort : (선택) 그림에 들이는 품 — 2026.12.04 주인님 지정: **캐릭터가 나오는 에셋은 "high"(23스텝), 캐릭터가 없는 에셋은 "medium"**.
           "high"   = 모델 nai-diffusion-5-full + 23스텝(steps를 따로 안 적으면) + tools/nai-style.json의 기본 negative(주인님이 정한 것)
           "medium" = 모델 nai-diffusion-5-full-medium(14스텝, nai.py MEDIUM_UC) — model을 따로 적어도 이게 이긴다
           안 적은 옛 주문은 지금 그대로(model 칸을 따른다)
  steps  : (선택) 생성 스텝 — 없으면 모델 기본(medium은 14). 주인님이 그림마다 더 들이기로 한 것만(예: 23)
"""

import json, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from nai import generate, sanitize_prompt, STYLE, split_tags, dedupe

ROOT = Path(__file__).resolve().parents[1]
SIZES = {"bg": (1216, 832), "stand": (832, 1216), "square": (1024, 1024), "pixel_char": (384, 512), "pixel_obj": (512, 512)}
_manifest = json.loads((ROOT / "tools/nai-assets.json").read_text(encoding="utf-8"))
items = _manifest["items"]
_batches = _manifest.get("batches", {})
args = []
for _a in sys.argv[1:]:
    if _a.startswith("--"):
        continue
    if _a.startswith("@") and _a[1:] in _batches:
        args.extend(_batches[_a[1:]])
    else:
        args.append(_a)
pick = set(args)
missing_only = "--missing" in sys.argv  # Actions: assets/<id>.webp 가 없는 것만(원본 PNG는 저장소에 없으므로)
LOOKS = json.loads((ROOT / "tools/nai-log.json").read_text(encoding="utf-8"))  # 인물 외형(읽기 전용)


def looks(cast, outfit=None):
    """인물 id(하나 또는 목록)의 외형(+선택한 의상) 태그.
    - tools/nai-log.json 항목이 객체이면 looks + outfits[outfit]을 조합한다.
    - outfit에 'default', 'home', 'school', 'idol', 'hanbok' 등을 넘기면 해당 의상 프롬프트까지 자동으로 붙인다.
    - 없는 id면 멈춘다(오타로 외형 없이 뽑히지 않게)."""
    ids = [cast] if isinstance(cast, str) else list(cast or [])
    out = []
    for c in ids:
        if c not in LOOKS:
            sys.exit(f"nai-log.json에 외형이 없는 인물: {c}")
        entry = LOOKS[c]
        if isinstance(entry, dict):
            base = entry.get("looks", "")
            cloth = (entry.get("outfits") or {}).get(outfit, "") if outfit else ""
            out.append(sanitize_prompt(", ".join(p for p in (base, cloth) if p), c))
        else:
            out.append(sanitize_prompt(entry, c))
    return ", ".join(out)


def default_seed(cast):
    """인물 id가 하나이고 tools/nai-log.json에 seed가 있으면 그 고유 시드를 돌려준다."""
    cid = cast if isinstance(cast, str) else (cast[0] if isinstance(cast, list) and len(cast) == 1 else None)
    if cid and isinstance(LOOKS.get(cid), dict):
        return LOOKS[cid].get("seed")
    return None


def join(*parts):
    return ", ".join(p for p in parts if p)


# pos: "spread" — 가로로 고르게(격자 열)
SPREAD = {1: ["C3"], 2: ["B3", "D3"], 3: ["A3", "C3", "E3"], 4: ["A3", "B3", "D3", "E3"], 5: ["A3", "B3", "C3", "D3", "E3"]}


def char_list(it):
    """주문 → 캐릭터 칸 목록. chars가 있으면 그것(외형 + prompt), 없고 cast가 있으면 인물마다 하나(외형 + outfit + char)."""
    if it.get("chars"):
        if it.get("cast"):
            sys.exit(f"{it['id']}: cast와 chars를 함께 쓰지 않는다 — 인물은 chars 안의 cast로")
        return [dict(c, prompt=sanitize_prompt(join(looks(c.get("cast"), c.get("outfit")), c.get("prompt", "")), c.get("cast"))) for c in it["chars"]]
    cast = it.get("cast")
    if not cast:
        return None
    ids = [cast] if isinstance(cast, str) else list(cast)
    extra = it.get("char", "")
    if isinstance(extra, list):
        extras = extra
    elif len(ids) == 1 or not extra:
        extras = [extra] * len(ids)
    else:
        sys.exit(f"{it['id']}: 인물이 여럿이면 char를 인물 순서대로 목록으로 적는다")
    pos = it.get("pos", "ai")
    if pos == "spread":
        pos = SPREAD.get(len(ids)) or sys.exit(f"{it['id']}: spread는 인물 5명까지 — pos를 목록으로")
    elif pos != "ai" and (not isinstance(pos, list) or len(pos) != len(ids)):
        sys.exit(f"{it['id']}: pos는 \"ai\"·\"spread\" 또는 인물 수만큼의 at 목록")
    out = []
    for i, cid in enumerate(ids):
        c = {"cast": cid, "prompt": sanitize_prompt(join(looks(cid, it.get("outfit")), extras[i] if i < len(extras) else ""), cid)}
        if isinstance(pos, list):
            c["at"] = pos[i]
        out.append(c)
    return out


def main():
    gen = ROOT / "assets/gen"; gen.mkdir(parents=True, exist_ok=True)
    failed = False
    skipped = 0  # 이미 있는 그림 — 한 줄씩 찍지 않고 끝에 개수만
    for it in items:
        if pick and it["id"] not in pick:
            continue
        png = gen / f"{it['id']}.png"
        if not pick and (png.exists() or (missing_only and (ROOT / f"assets/{it['id']}.webp").exists())):
            skipped += 1; continue
        w, h = (it["w"], it["h"]) if ("w" in it and "h" in it) else SIZES[it.get("size", "bg")]
        single_cast = it.get("cast") or (it["chars"][0].get("cast") if isinstance(it.get("chars"), list) and len(it["chars"]) == 1 else None)
        seed = it.get("seed") or default_seed(single_cast) or random.randint(1, 2**32 - 1)
        # 프롬프트 칸: 장면만(인물 외형은 캐릭터 칸으로 — 여기서 cast로 sanitize하지 않는다)
        prompt = sanitize_prompt(join("transparent background" if it.get("transparent") else "", it.get("prompt", "")))
        init = it.get("init")
        chars = char_list(it)
        if chars:   # 옛 주문 호환: 프롬프트 칸에 섞여 있던 인물 외형 태그(그 인물 looks에 있는 것)는 캐릭터 칸으로만
            own = {t.lower() for c in chars for t in split_tags(looks(c.get("cast"), c.get("outfit")) if c.get("cast") else "")}
            own -= {"1girl", "1boy", "solo"}   # 인원수 태그는 프롬프트 칸에 남긴다
            moved = [t for t in split_tags(prompt) if t.lower() in own]
            if moved:
                prompt = ", ".join(t for t in split_tags(prompt) if t.lower() not in own)
                print(f"  {it['id']}: 프롬프트 칸의 인물 외형 태그 {len(moved)}개는 캐릭터 칸으로만 —", ", ".join(moved[:6]))
        eff_model = it.get("model", STYLE["model"])
        steps = it.get("steps")
        if it.get("effort") == "high":      # 캐릭터가 나오는 에셋(2026.12.04 주인님 지정)
            if eff_model.startswith("nai-diffusion-5-full-medium") and not it.get("cutin"):
                eff_model = "nai-diffusion-5-full"
            steps = steps or 23
        elif it.get("effort") == "medium":  # 캐릭터가 없는 에셋
            eff_model = "nai-diffusion-5-full-medium"
        extra_neg = join(STYLE["negative"] if (it.get("effort") == "high" and eff_model.startswith("nai-diffusion-5-full-medium")) else "", it.get("negative", ""))
        try:
            try:
                png.write_bytes(generate(prompt, w, h, seed, eff_model,
                                         init=(ROOT / init) if init else None, strength=it.get("strength", 0.6),
                                         negative=extra_neg, chars=chars, style=it.get("style"),
                                         rating=it.get("rating"), nsfw=it.get("nsfw"), item_id=it["id"],
                                         steps_override=steps))
            except SystemExit:
                raise   # 캐릭터 칸을 버리고 한 줄로 합쳐 다시 뽑지 않는다(그게 외형이 섞이던 원인) — 실패로 남긴다
        except SystemExit as e:  # 한 장이 실패해도 나머지는 계속
            print("실패", it["id"], e); failed = True; continue
        print("생성", png.name, "seed", seed)
        try:
            from PIL import Image, ImageDraw
            im = Image.open(png)
            if it.get("silhouette"):
                # 모브용 검은 실루엣: 알파만 살려 먹빛 단색으로 칠하고, 선이 무르지 않게 2배로 키운다
                a = im.convert("RGBA").getchannel("A")
                a = a.point(lambda v: 0 if v < 40 else (255 if v > 200 else v))
                a = a.resize((a.width * 2, a.height * 2), Image.LANCZOS)
                sil = Image.new("RGBA", a.size, (22, 18, 28, 255)); sil.putalpha(a)
                sil.save(ROOT / f"assets/{it['id']}.webp", "WEBP", quality=90, method=5)
                print("  실루엣:", "알파 있음" if a.getextrema()[0] < 255 else "알파 없음(배경 지우기 필요)")
            elif it.get("transparent"):
                rgba = im.convert("RGBA")
                alpha = im.mode == "RGBA" and rgba.getchannel("A").getextrema()[0] < 255
                if not alpha:
                    rgb = rgba.convert("RGB"); W0, H0 = rgb.size; bgc = rgb.getpixel((0, 0))
                    mask = Image.new("L", (W0, H0), 0)
                    px_rgb = rgb.load(); px_m = mask.load()
                    for yy in range(H0):
                        for xx in range(W0):
                            r0, g0, b0 = px_rgb[xx, yy]
                            if abs(r0 - bgc[0]) + abs(g0 - bgc[1]) + abs(b0 - bgc[2]) <= 36:
                                px_m[xx, yy] = 255
                    for sx, sy in [(0, 0), (W0 - 1, 0), (0, H0 - 1), (W0 - 1, H0 - 1)]:
                        if mask.getpixel((sx, sy)) == 255:
                            ImageDraw.floodfill(mask, (sx, sy), 128)
                    a_ch = mask.point(lambda v: 0 if v == 128 else 255)
                    rgba.putalpha(a_ch)
                    alpha = a_ch.getextrema()[0] < 255
                print("  투명 배경:", "있음" if alpha else "없음(배경 지우기 필요)")
                if it.get("outSize"):
                    ow, oh = it["outSize"]
                    if it.get("trim"):
                        bb = rgba.getchannel("A").point(lambda v: 255 if v > 110 else 0).getbbox()
                        if bb: rgba = rgba.crop(bb)
                    rgba = rgba.resize((ow, oh), Image.NEAREST)
                    rgba.save(ROOT / f"assets/{it['id']}.webp", "WEBP", lossless=True)
                else:
                    rgba.save(ROOT / f"assets/{it['id']}.webp", "WEBP", quality=88, method=5)
            else:
                if it.get("outSize"):
                    ow, oh = it["outSize"]
                    im = im.resize((ow, oh), Image.NEAREST)
                im.convert("RGB").save(ROOT / f"assets/{it['id']}.webp", "WEBP", quality=85, method=5)
        except ImportError:
            pass
        time.sleep(4)
    if skipped:
        print(f"이미 있는 그림 {skipped}장은 건너뜀")
    if failed:
        sys.exit("일부 에셋 생성 실패")


if __name__ == "__main__":
    main()
