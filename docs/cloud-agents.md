# 클라우드 VM 에이전트 지원 안내 (Meta Muse · Claude Duet · Pickle)

`hwpx-docs`는 기존 Claude Code · Codex · Antigravity 플러그인 통로(`skills/`, `plugin.json`, `.claude-plugin/`, `.codex-plugin/`, `addons/`)를 그대로 유지하면서, 클라우드 가상머신(VM) 기반 상시·개인 AI 에이전트에서도 바로 쓸 수 있는 공용 스킬 어댑터([`adapters/cloud-vm/hwpx-docs/SKILL.md`](../adapters/cloud-vm/hwpx-docs/SKILL.md))와 설치·패키징 도구를 제공합니다.

## 클라우드 VM 에이전트에서 특히 효과적인 이유

Meta Muse 같은 클라우드 에이전트는 **리눅스 격리 가상머신(VM)** 위에서 동작하므로 Windows 전용인 한컴오피스 한글 프로그램을 설치할 수 없는 구조적 제약이 있습니다.

`hwpx-docs`는 한글 프로그램 없이 **Python 3.10+ 표준 라이브러리만**으로 한글 2024 호환 `.hwpx`와 `.hwp` 문서를 직접 만들고, 읽고, 양식을 채우고, 공문 규칙(`gongmun-check`)과 가독성(`readability`)·쪽 맞춤(`pagefit`)을 점검하며, 자체 SVG/HTML 미리보기까지 생성합니다. 따라서 한글 설치가 제한된 클라우드 VM 환경에서 특히 효과가 큽니다. 생성된 파일은 원본 템플릿의 글꼴 지정을 그대로 유지하므로 사용자 PC의 한글에서 열면 원래 글꼴로 표시됩니다.

## 플랫폼별 검증 상태

| 에이전트 | 검증 상태 | 지원 방식 | 비고 |
|---|---|---|---|
| **Meta Muse** | **실측 완료** (2026-12-15, 리눅스 VM) | 공개 저장소 클론 + 커스텀 스킬 배치 (`--target muse`) | 한글 없이 `md`·`text`·`slots`·`preview`(SVG/HTML), 공문 3건 + 복합 공문 1건 생성, `gongmun-check` 4/4 통과 |
| **Claude Duet** | **미실측** (규격 기반 지원) | Claude.ai `Customize > Skills` 자립형 `.zip` 업로드 (`--target duet`) 또는 컨테이너 CLI | 실제 Claude Duet 세션 실행은 아직 실측하지 않음 |
| **Pickle (피클)** | **미실측** (규격 기반 지원) | 오픈 Agent Skills(`SKILL.md`) 표준 폴더 설치 또는 자립형 `.zip` 내보내기 (`--target pickle`) | 실제 Pickle 환경 실행은 아직 실측하지 않음 |

## 에이전트별 설치 및 사용법

### 1. Meta Muse (실측 완료)

Meta Muse의 리눅스 VM에서는 별도 로그인 없이 공개 저장소를 클론하고 커스텀 스킬을 배치합니다.

```bash
git clone https://github.com/BlackBuddle/hwpx-docs.git ~/workspace/tools/hwpx-docs
python3 ~/workspace/tools/hwpx-docs/tools/install_local.py --target muse
```

- 기본 설치 경로: `~/workspace/custom-skills/hwpx-docs/SKILL.md` (`--skills-dir`로 변경 가능)
- 저장소 없이 스킬 폴더 안에 실행 파일까지 함께 넣으려면 `--standalone` 옵션을 붙입니다.
- 대화창에서 바로 시키고 싶다면 아래 문구를 그대로 붙여 넣으십시오.
  > `https://github.com/BlackBuddle/hwpx-docs` 저장소를 `~/workspace/tools/hwpx-docs`에 클론하고 `python3 ~/workspace/tools/hwpx-docs/tools/install_local.py --target muse`를 실행해 `hwpx-docs` 스킬을 등록해 줘.

### 2. Claude Duet (미실측 · 규격 기반 지원)

Claude Duet은 본계정(`claude.ai`)에 등록한 Custom Skills를 이어받아 사용합니다. 아래 명령으로 `SKILL.md`와 실행 런타임(`lib/`·`presets/`·`templates/`·`docs/`·`gongmun-style` 참고문서, 테스트 시료 제외)이 모두 들어간 **자립형 `.zip`**을 만든 뒤 업로드합니다.

```bash
python tools/install_local.py --target duet
# 기본 출력: ./hwpx-docs-duet-skill.zip (--zip-out으로 경로 지정 가능)
```

1. `claude.ai` → **Customize > Skills**에서 `hwpx-docs-duet-skill.zip`을 업로드합니다. (단일 최상위 폴더 `hwpx-docs/SKILL.md`, 소문자·하이픈 `name: hwpx-docs` 규격 준수)
2. 스킬 토글을 켜면 자립형 번들 안의 `<skill_dir>/lib/hd.py`가 바로 실행되므로, 외부 `git clone`이 막힌 샌드박스에서도 동작하도록 설계했습니다.
3. 클라우드 컨테이너에서 직접 저장소를 클론할 수 있는 환경이라면 `adapters/cloud-vm/hwpx-docs/SKILL.md`를 그대로 쓸 수도 있습니다.

> **주의**: 위 절차는 Claude.ai Custom Skills ZIP 규격에 맞춰 패키징·로컬 추출 실행까지 검증했으나, 실제 Claude Duet 세션에서의 동작은 아직 실측하지 않았습니다.

### 3. Pickle (미실측 · 규격 기반 지원)

Pickle은 오픈 **Agent Skills(`SKILL.md`)** 표준 패키징 또는 지정 경로 설치 방식으로 지원합니다.

```bash
# 자립형 Agent Skills ZIP 내보내기 (기본: ./hwpx-docs-pickle-skill.zip)
python tools/install_local.py --target pickle

# 또는 특정 스킬 폴더에 직접 설치 (자립형 런타임 포함 시 --standalone 추가)
python tools/install_local.py --target pickle --skills-dir <스킬_폴더_경로> --standalone
```

- 대화창에서 직접 설정할 경우:
  > `https://github.com/BlackBuddle/hwpx-docs` 저장소의 `adapters/cloud-vm/hwpx-docs/SKILL.md` 규칙에 따라 `python3 lib/hd.py`로 HWPX/HWP 문서를 만들고 `--no-png`로 SVG/HTML 미리보기를 생성해 줘.

> **주의**: Pickle 지원은 오픈 Agent Skills(`SKILL.md`) 표준과 자립형 실행 번들에 기반하며, 실제 Pickle 환경에서의 동작은 아직 실측하지 않았습니다.

## Meta Muse 리눅스 VM 실측 결과 및 시행착오 (2026-12-15)

실제 Meta Muse 리눅스 VM(한글 미설치 환경)에서 `python3 lib/hd.py`로 아래 작업을 검증했습니다.

- **검증 통과**: Markdown → HWPX(`md`), 텍스트 추출(`text`), 편집 슬롯 조회(`slots`), 자체 렌더러 미리보기(`preview` → SVG/HTML), `templates/gongmun.json` 기반 공문 3건 + 복합 공문 1건(표·병합 셀 신청서·붙임·발신명의·꼬리말·쪽번호) 생성, `gongmun-check` 4건 모두 통과.

실측 과정에서 확인된 시행착오 6건과 우회 방법은 `adapters/cloud-vm/hwpx-docs/SKILL.md`에도 반영되어 있습니다.

1. **`hd selftest` 일부 실패**: `render`, `check`, `tmpdir`, `pagefit`, `preview` 5개 모듈이 실패합니다. Windows·한글·글꼴을 전제로 한 검사라 리눅스 VM과 맞지 않으며, 핵심 문서 생성·읽기 모듈은 통과합니다.
2. **미리보기 PNG 출력 불가**: `preview`의 PNG 변환은 Windows용 Microsoft Edge가 필요합니다. 리눅스 VM에서는 `--no-png`를 붙여 SVG/HTML을 생성하고, PNG 이미지가 꼭 필요할 때만 Chromium으로 캡처합니다.
3. **Chromium 캡처 여백 함정**: 뷰포트를 A4 폭(`794px`, 96 dpi 기준)보다 넓게(예: `900px`) 잡으면 오른쪽에 빈 여백이 붙습니다. 문서 파일 자체는 정상이며, `<svg>` 쪽 요소 크기에 맞춰 `794px` 기준으로 요소 캡처해야 정확합니다.
4. **HWP 변환(`convert`) vs HWP 생성 구분**: `hd convert`는 Windows + 한글 2024 + `pywin32`가 필요합니다. 반면 새 문서를 만들 때 출력 파일명을 `.hwp`로 지정하는 경로(`build`, `md`, `html`)와 `hd hwp tohwpx`/`fromhwpx`는 한글 없이 리눅스 VM에서도 동작합니다.
5. **가독성 점검 반영**: `readability` 점검이 마지막 줄 홀로 떨어짐("바랍니다.", "끝."), 양쪽맞춤 간격 과다, 좁은 표 칸 줄 접힘을 지적할 수 있습니다. 전달 전 `hd readability spec.json --fix spec.json` 또는 `hd pipe make`로 자동 보정하는 것을 권장합니다.
6. **VM 글꼴 대체**: 리눅스 VM에 휴먼명조·함초롬 계열 글꼴이 없어 로컬 미리보기는 대체 글꼴로 표시됩니다. 생성된 `.hwpx`/`.hwp` 내부의 글꼴 지정은 템플릿 그대로 유지되므로 한글에서 열면 원래 글꼴로 표시됩니다.

## 기존 플러그인 통로 보존

클라우드 VM 어댑터(`adapters/cloud-vm/hwpx-docs/SKILL.md`)는 기존 Claude Code(`.claude-plugin/`), Codex(`.codex-plugin/`, `.agents/`), Antigravity(`plugin.json`), 기본 스킬 11종(`skills/`), 추가 플러그인(`addons/`)을 수정하지 않고 독립적으로 추가되었습니다.

---

## English Summary

Cloud VM agents such as **Meta Muse** run inside isolated Linux VMs where Windows-only Hancom Office Hangul cannot be installed. Because `hwpx-docs` creates, reads, edits, fills forms, runs official-document checks (`gongmun-check`), fits pages, and renders SVG/HTML previews for both `.hwpx` and `.hwp` using only the Python 3.10+ standard library, it is particularly effective in Hangul-restricted VM environments.

- **Meta Muse — Field-tested (2026-12-15, Linux VM)**: Verified `md`, `text`, `slots`, `preview` (SVG/HTML), 3 official documents + 1 multi-page complex form, and 4/4 `gongmun-check` passes without Hangul. Install with `python3 tools/install_local.py --target muse`.
- **Claude Duet — Untested (spec-based)**: Package a self-contained Claude.ai Custom Skill ZIP (`hwpx-docs/SKILL.md` + runtime) via `python tools/install_local.py --target duet`.
- **Pickle — Untested (spec-based)**: Export an open Agent Skills `SKILL.md` folder or self-contained ZIP via `python tools/install_local.py --target pickle`.
- Existing Claude Code, Codex, and Antigravity plugin paths (`skills/`, `plugin.json`, `.claude-plugin/`, `.codex-plugin/`, `addons/`) remain untouched.
