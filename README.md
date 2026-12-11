# Perplexity completion alert (project runa)

A Windows program that plays a sound and shows a popup when a response finishes in the Perplexity desktop app. Licensed under [MIT](LICENSE).

![Main window in English](docs/main.png)
![Window selection in English](docs/window_pick.png)
![Completion popup in English](docs/popup.png)

You do not need Python. Download `PerplexityDoorBell.exe` from the release and run it. It does not read the answer, the text in the input box, or login information, and it does not click or type in the Perplexity window.

Perplexity does not send a completion event. The program watches the on-screen stop button, found by a name that ends with `(Esc)`, such as `응답 중지(Esc)` in Korean or `Zatrzymaj odpowiedź (Esc)` in Polish. When that button was visible and then stays gone for one second, it alerts once. A normal finish, a cancel, and an error stop share that alert. A missing window, a failed read, and a minimized window do not.

The window language of this program is 한국어, English, 中文, 日本語, or Polski. Detection does not depend on the interface language of Perplexity, because it looks for the `(Esc)` ending of the stop button name.

## Requirements

- Windows 10 or Windows 11
- The [Perplexity desktop app](https://www.perplexity.ai/download)

## Download

1. Get `PerplexityDoorBell.exe` from the [release](https://github.com/N3skafe/perplexity-door-bell/releases/latest).
2. Put it in any folder and double-click it.
3. If Windows says it cannot verify the publisher, that is because the file is not signed. Review it, then choose to run it.

The first launch creates `sounds\done.wav` next to the exe. Language, sound, and popup settings are kept the next time you open the program. They are stored in `config.json` beside the exe when that folder can be updated. When it cannot, they are stored in `%LOCALAPPDATA%\PerplexityDoorBell\config.json` instead. An existing `config.json` beside the exe is copied there once.

## How to use

Watching starts as soon as the program opens.

- **Language**: 한국어, English, 中文, 日本語, Polski. This is the language of this program’s window. The main window and an open completion popup change immediately.
- **Select window**: choose which Perplexity window to watch. The list shows the title, window handle, and process ID. Choose **Automatic** to go back to automatic search. If the pinned window closes, automatic search resumes.
- **Browse**: choose a wav file for the alert.
- **Preview**: play the selected sound.
- **Show a popup when it finishes**: turn the completion popup on or off.
- **Popup display time**: seconds before the popup closes by itself. `0` keeps it until you close it.
- **Show thread title in the alert**: show the title of the watched thread in the popup.
- **Bring the Perplexity window to the front when the popup closes**: when the popup closes, by button or by itself, the Perplexity window is restored and focused.
- **Start with Windows**: start the program when you sign in.
- **Start minimized to tray**: keep the program in the tray. This needs `pystray` and `Pillow`.

If you quit Perplexity and open it again, the program finds the new window by process name, window class, and the input box. Hidden and minimized windows are skipped, so only one window is found.

## When it alerts

It alerts once when the on-screen stop button, whose name ends with `(Esc)`, appears and then stays gone for one second. A normal finish, a cancel, and a stop caused by an error all use this alert. Each generation plays the sound only once.

## When it does not alert

- Perplexity is closed
- The window could not be read
- The window is minimized
- A question that was minimized is already finished when you open the window again

While the window is minimized, the program can only tell that the app is still running. It cannot tell whether an answer is still being generated or has finished until the window is restored.

## What it does not read

It does not read the answer, the text in the input box, or login information. It does not send any of that over the network. It does not click, type, or otherwise control the Perplexity window. The only time it brings the Perplexity window forward is after the popup closes, and only if you turned that option on.

## Build it yourself

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm doorbell.spec
```

The built file is `dist\PerplexityDoorBell.exe`.

---

# Perplexity 완료 알림

Perplexity 데스크톱 앱이 답을 만드는 동안 그 창을 읽고, 중지 버튼이 사라지면 소리와 팝업으로 알려 주는 Windows 프로그램입니다. 현재 릴리스는 1.1.3이고, 라이선스는 [MIT](LICENSE)입니다. Python 없이 exe만 실행합니다.

답 본문, 입력란의 글, 로그인 정보는 읽지 않습니다. 창을 클릭하거나 입력하지도 않습니다.

## 설계가 답한 문제

완료와 취소를 화면만으로 구분할 수 없고, 창을 닫거나 최소화한 것을 완료로 보면 안 됩니다. Perplexity는 완료 이벤트를 주지 않으므로, “끝났다”는 버튼보다 “진행 중 표시가 보였다가 잠깐 동안 없는지”를 신호로 씁니다.

## 동작

0.5초마다 `Perplexity.exe`, 클래스 `Chrome_WidgetWin_1`인 창 중에서 숨겨지거나 최소화되지 않은 창을 고릅니다. 창 제목은 보지 않습니다. 입력란은 `ask-input`이 하나일 때 그것을 쓰고, 없으면 화면에 보이는 `composer-editable`이 하나일 때만 씁니다. 없거나 둘 이상이면 알리지 않습니다. 창이 여러 개면 `창 선택`으로 감시할 창을 직접 고를 수 있습니다.

화면 안의 중지 버튼이 보였다가 1초 동안 없으면 한 번 알립니다. 중지 버튼은 이름이 `(Esc)`로 끝나는 버튼으로 찾습니다. 예: `응답 중지(Esc)`, `Zatrzymaj odpowiedź (Esc)`. 정상 종료, 취소, 오류 정지가 같은 알림입니다. 앱을 끄거나, 읽기에 실패하거나, 최소화된 동안에는 알리지 않습니다. 다시 켜지면 프로세스와 입력란으로 새 창을 찾습니다.

버튼 이름과 입력란은 UI Automation으로 봅니다. 픽셀이나 네트워크로 답을 가져오지 않습니다. 알림음은 직접 만든 `sounds/done.wav`입니다. 팝업은 초점을 가져가지 않습니다. 포커스를 받으면 Windows 알림음이 하나 더 나기 때문입니다. 배포는 PyInstaller 단일 exe이고 서명은 없습니다.

## 고친 과정

공개 릴리스는 v1.0.0, v1.0.1(2026-10-13), v1.1.1(2026-11-03), v1.1.2, v1.1.3(2026-12-10)입니다. v1.1.0 태그는 없습니다. 1.1.0은 올리기 전 시험 빌드였습니다.

### 완료와 취소를 버튼으로 가를 수 없었다

정상 완료와 사용자 취소 뒤에 둘 다 `조사 완료`로 시작하는 버튼이 남고, `응답 중지(Esc)`는 없었습니다. 그 화면만으로는 둘을 구분할 수 없어서, `조사 완료` 버튼을 완료 신호로 쓰는 쪽은 관측 단계에서 버렸습니다. 보이던 중지 버튼이 1초 동안 사라지면 한 번 알리고, 취소와 오류 정지도 같은 알림에 넣었습니다. 창이 없거나 읽기에 실패하거나, 최소화되었거나, 화면 밖에만 있는 같은 이름 버튼은 완료로 보지 않습니다.

### 얕은 UI 트리를 성공으로 보지 않았다

첫 조회는 Pane 12개뿐이었습니다. 깊이 제한을 푼 트리는 요소 645개, 조회 오류 0이었습니다. 입력란을 못 찾으면 상태를 알 수 없는 것으로 두고 알리지 않습니다.

### 알림음이 두 번 났다

알림 파일을 `done.wav`로 골라도, 팝업이 닫기 버튼에 포커스를 주면 Windows 알림음이 따라왔습니다. 팝업을 일단 숨긴 뒤 활성화하지 않는 창으로 작업 영역 오른쪽 아래에 보이게 하고, 재생에는 `SND_NODEFAULT`를 씁니다.

### 업데이트 뒤 대화 화면만 감지가 끊겼다

기존 창에서는 동작하는데, 대화 화면으로 넘어가면 감지하지 못했습니다. 처음에는 창 제목이 바뀐 것으로 보았습니다. 떠 있는 창을 읽어 보니 제목은 그대로 `Perplexity`였습니다. 옆 버튼 이름이 `파일 또는 도구 추가`에서 `추가`로 바뀐 것도 원인이 아니었습니다. 완료 판정은 그 목록이 아니라 중지 버튼입니다.

막힌 곳은 후속 질문 입력란이었습니다. `ask-input`이 없고, 클래스에 `composer-editable`이 있으며, 접근성 이름은 `후속 질문하기`였습니다. 식별자가 없으면 중지 버튼을 보기 전에 읽기 실패로 끝났습니다. `ask-input`이 하나면 그것을 쓰고, 없으면 화면에 보이는 `composer-editable`이 하나일 때만 입력란으로 봅니다. 없거나 둘 이상이면 알리지 않습니다. 이미 있는 설정의 소리와 언어는 덮어쓰지 않고, 없던 클래스 토큰만 추가합니다. 그 대화 창을 읽는 데는 성공했습니다. 답을 끝까지 생성해서 소리가 났는지는 그때 기록하지 않았습니다.

### 언어를 바꿔도 창이 한국어였다

1.1.1 릴리스 노트에는 언어를 바꾸면 창 문구가 바로 바뀐다고 적혀 있었고, 콤보박스 값을 코드로 넣는 검사는 통과했습니다. 목록을 직접 고르면 드롭다운만 바뀌고 제목, 버튼, 팝업은 한국어로 남았습니다. 이 Windows Tk에서는 목록 클릭 뒤 순번이 비는 경우가 있어서, 순번을 다시 읽으면 화면을 다시 그리지 않았습니다.

1.1.2는 화면에 보이는 언어 이름으로 바로 그리도록 고쳤습니다. 설치 파일은 `C:\PerplexityDoorBell.exe`였고, 그 옆의 `config.json`은 쓸 수 없었습니다. 저장이 거절되면 그 예외가 화면을 다시 그리기 전에 나서, 목록만 바뀌고 나머지와 팝업은 한국어로 남았습니다.

1.1.3은 저장이 거절되어도 화면을 먼저 바꿉니다. exe 옆에 설정을 쓸 수 없으면 `%LOCALAPPDATA%\PerplexityDoorBell\config.json`에 저장합니다. 설치된 1.1.3에서 언어를 日本語로 바꾸면 창 제목과 저장값이 함께 바뀌는 것을 확인했습니다.

### 폴란드어 화면에서 감지가 안 되고 창이 둘로 잡혔다

폴란드어 Perplexity에서는 중지 버튼 이름이 `Zatrzymaj odpowiedź (Esc)`라서 한국어 이름만 보던 감지가 `Idle`에 머물렀습니다. 이제 이름이 `(Esc)`로 끝나는 버튼도 중지 버튼으로 봅니다. 같은 환경에서 창이 둘로 잡혀 알리지 않던 문제는, 숨겨지거나 최소화된 창을 후보에서 빼고 창 제목 의존을 없애서 풀었습니다. 창을 직접 고르는 `창 선택`도 이때 넣었습니다.

## 지금 한계

- 최소화 중에는 앱이 켜져 있는지만 압니다. 생성이 끝났는지는 창을 펼친 뒤에만 구분합니다.
- 창을 앞쪽으로 만들거나 최소화하는 실기 확인은 하지 않았습니다. 창을 활성화하거나 크기를 바꾸지 않으려고 단위 테스트로 대신했습니다.
- exe는 서명되어 있지 않습니다.

## 필요한 것

- Windows 10 또는 Windows 11
- [Perplexity 데스크톱 앱](https://www.perplexity.ai/download)

Perplexity 화면 언어와는 상관없이 동작합니다. 중지 버튼 이름이 `(Esc)`로 끝나기만 하면 됩니다.

## 받는 방법

1. [릴리스](https://github.com/N3skafe/perplexity-door-bell/releases/latest)에서 `PerplexityDoorBell.exe`를 받습니다.
2. 원하는 폴더에 두고 두 번 클릭합니다.
3. Windows가 게시자를 확인할 수 없다는 창을 띄우면, 서명이 없는 파일이라서 그렇습니다. 내용을 확인한 뒤 실행을 선택합니다.

처음 실행하면 exe 옆에 `sounds\done.wav`가 만들어집니다. 언어, 소리, 팝업 설정은 다음에 켜도 유지됩니다. 그 폴더에 쓸 수 있으면 exe 옆 `config.json`에 저장하고, 쓸 수 없으면 `%LOCALAPPDATA%\PerplexityDoorBell\config.json`에 저장합니다. exe 옆에 이미 설정이 있으면 그 내용을 한 번 복사합니다.

## 쓰는 방법

실행하면 감시가 바로 시작됩니다.

- **언어**: 한국어, English, 中文, 日本語, Polski. 이 프로그램 화면의 언어입니다. 본 창과 이미 떠 있는 완료 팝업이 바로 바뀝니다.
- **창 선택**: 감시할 Perplexity 창을 직접 고릅니다. 목록에 제목, 창 번호, PID가 보입니다. **자동**을 고르면 자동 검색으로 돌아갑니다. 고른 창이 닫혀도 자동 검색으로 돌아갑니다.
- **찾아보기**: 알림에 쓸 wav 파일을 고릅니다.
- **들어보기**: 고른 소리를 미리 듣습니다.
- **끝났을 때 팝업 표시**: 완료 팝업을 켜거나 끕니다.
- **팝업 표시 시간**: 팝업이 저절로 닫히기까지의 초입니다. `0`이면 닫을 때까지 둡니다.
- **알림에 스레드 제목 표시**: 감시 중인 스레드의 제목을 팝업에 보여 줍니다.
- **알림을 닫으면 Perplexity 창을 앞으로 가져오기**: 팝업이 닫히면(버튼이든 저절로든) Perplexity 창을 복원하고 앞으로 가져옵니다.
- **Windows 시작 시 실행**: 로그인할 때 프로그램을 시작합니다.
- **트레이로 최소화해서 시작**: 프로그램을 트레이에 둡니다. `pystray`와 `Pillow`가 필요합니다.

Perplexity를 끄고 다시 켜도, 프로세스 이름과 창 클래스, 입력란으로 새 창을 다시 찾습니다. 숨겨지거나 최소화된 창은 건너뜁니다.

## 알림이 나올 때

화면에 이름이 `(Esc)`로 끝나는 중지 버튼이 보였다가 1초 동안 사라지면 한 번 알립니다. 정상으로 끝난 경우, 사용자가 취소한 경우, 오류로 멈춘 경우가 모두 이 알림에 포함됩니다. 같은 생성에는 소리가 한 번만 납니다.

## 알림이 나오지 않을 때

- Perplexity를 끈 경우
- 창을 읽지 못한 경우
- 창이 최소화되어 있는 동안
- 최소화되어 있던 그 질문이, 창을 다시 연 직후에 이미 끝나 있는 경우

최소화 중에는 앱이 켜져 있는지만 알 수 있습니다. 답을 만드는 중인지, 끝났는지는 창을 펼친 뒤에야 구분합니다.

## 읽지 않는 것

답변 본문, 입력란에 쓴 글, 로그인 정보는 읽지 않습니다. 네트워크로 보내지도 않습니다. 클릭이나 키 입력으로 Perplexity 창을 조작하지 않습니다. Perplexity 창을 앞으로 가져오는 것은 팝업이 닫힌 뒤, 그 옵션을 켠 경우뿐입니다.

## 직접 빌드

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm doorbell.spec
```

결과 파일은 `dist\PerplexityDoorBell.exe`입니다.
