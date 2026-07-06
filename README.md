# donga_STT

Groq Whisper 기반 실시간 음성 인식(STT) 프로젝트입니다.
PC 마이크 입력을 받아 한국어 음성을 텍스트로 변환하고, 변환된 자막을 화면에 표시한 뒤 Arduino로 같은 문자열을 전송합니다.

## 개요

이 프로젝트는 다음 흐름으로 동작합니다.

1. PC 마이크에서 오디오를 실시간으로 수집합니다.
2. 주변 소음을 기준으로 임계값을 자동 보정합니다.
3. 사용자의 발화가 감지되면 짧은 구간을 녹음합니다.
4. 녹음한 음성을 Groq STT API로 전송합니다.
5. 반환된 텍스트를 Tkinter 자막 창에 표시합니다.
6. 같은 텍스트를 시리얼 통신으로 Arduino에 전달합니다.

## 주요 기능

- 실시간 마이크 입력 감지
- 발화 시작/종료 자동 판별
- Groq Whisper 모델 기반 STT
- 한국어 입력 기본 지원
- 상단 고정 자막 창 표시
- Arduino 시리얼 출력 연동

## 프로젝트 구조

```text
donga_STT/
|- main.py                    # 메인 실행 파일
|- main1.py                   # 현재 비어 있는 파일
|- requirements.txt           # Python 의존성 목록
|- .gitignore
|- README.md
`- sketch_jul6a/
   `- sketch_jul6a.ino        # Arduino 시리얼 수신 예제
```

## 요구 사항

- Windows 환경 권장
- Python 3.11 이상 권장
- 인터넷 연결
- 마이크 장치
- Groq API 키
- Arduino 보드(선택)

## 설치 방법

### 1. 저장소 클론

```bash
git clone https://github.com/202610808-ux/donga_STT.git
cd donga_STT
```

### 2. 가상환경 생성 및 활성화

```bash
python -m venv .venv
.venv\Scripts\activate
```

### 3. 패키지 설치

```bash
pip install -r requirements.txt
```

## 환경 변수 설정

루트 경로에 `.env` 파일을 만들고 아래처럼 설정하면 됩니다.

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=whisper-large-v3-turbo
INPUT_LANGUAGE=ko
MIC_NAME=
ARDUINO_PORT=COM3
BAUD_RATE=9600
GROQ_PROMPT=
```

### 환경 변수 설명

- `GROQ_API_KEY`: 필수. Groq API 인증 키
- `API_KEY`: `GROQ_API_KEY` 대신 사용할 수 있는 대체 키 이름
- `GROQ_MODEL`: 사용할 STT 모델. 기본값은 `whisper-large-v3-turbo`
- `INPUT_LANGUAGE`: 입력 언어 코드. 기본값은 `ko`
- `MIC_NAME`: 특정 마이크 이름을 지정할 때 사용
- `ARDUINO_PORT`: Arduino 연결 포트. 기본값은 `COM3`
- `BAUD_RATE`: 시리얼 통신 속도. 기본값은 `9600`
- `GROQ_PROMPT`: STT 보정용 추가 프롬프트

## 실행 방법

```bash
python main.py
```

실행하면 콘솔에 사용 가능한 입력 장치 목록이 출력되고, 프로그램이 다음 순서로 진행됩니다.

- Arduino 시리얼 연결 시도
- Tkinter 자막 창 생성
- 마이크 소음 레벨 자동 보정
- 발화 감지 후 Groq API 전송
- 인식 결과를 자막 및 시리얼로 출력

## 동작 방식

### 1. 마이크 선택

`main.py`는 다음 우선순위로 입력 장치를 고릅니다.

1. `.env` 또는 시스템 환경변수의 `MIC_NAME`
2. 이름에 Bluetooth 관련 키워드가 포함된 장치
3. 첫 번째로 탐지된 입력 장치

### 2. 발화 감지

프로그램은 짧은 블록 단위로 오디오를 읽고 RMS 에너지를 계산합니다.
초기 소음 구간을 측정한 뒤 임계값을 정하고, 이 값을 넘으면 발화가 시작된 것으로 판단합니다.

기본 설정값:

- 샘플레이트: `16000 Hz`
- 채널 수: `1`
- 최대 녹음 길이: `6.0초`
- 최소 녹음 길이: `0.6초`
- 무음 종료 대기: `0.8초`
- 초기 소음 보정 시간: `1.5초`

### 3. STT 요청

녹음된 음성은 WAV로 인코딩된 뒤 아래 Groq 엔드포인트로 전송됩니다.

- `https://api.groq.com/openai/v1/audio/transcriptions`

응답 JSON의 `text` 값을 읽어 최종 자막으로 사용합니다.

### 4. Arduino 전송

인식된 문자열은 줄바꿈(`\n`)을 붙여 시리얼로 전송됩니다.
Arduino 스케치는 `readStringUntil('\n')`로 한 줄씩 받아 시리얼 모니터에 출력합니다.

## Arduino 사용 방법

`sketch_jul6a/sketch_jul6a.ino` 파일을 Arduino IDE에서 업로드하면 됩니다.

현재 스케치는 다음 기능을 합니다.

- `9600` baud로 시리얼 시작
- PC에서 전달된 자막 한 줄 수신
- 시리얼 모니터에 수신 텍스트 출력

필요하면 이 부분을 LCD 출력, 모터 제어, LED 표시 등으로 확장할 수 있습니다.

## 의존성

`requirements.txt` 기준:

- `numpy`
- `pyserial`
- `requests`
- `soundcard`

표준 라이브러리로는 아래 모듈을 사용합니다.

- `tkinter`
- `threading`
- `wave`
- `time`
- `io`
- `math`
- `pathlib`

## 주의 사항

- `.env` 파일은 Git에 올리면 안 됩니다.
- 실제 API 키가 노출되면 즉시 폐기 후 재발급해야 합니다.
- Bluetooth 마이크는 장치 이름이 환경마다 다를 수 있으므로 `MIC_NAME`을 명시하는 편이 안정적입니다.
- Arduino가 연결되지 않아도 프로그램은 실행되지만, 시리얼 전송은 비활성화됩니다.

## 문제 해결

### 프로그램 시작 직후 종료되는 경우

원인:
- `.env`에 `GROQ_API_KEY` 또는 `API_KEY`가 없음

해결:
- `.env` 파일에 API 키를 설정한 뒤 다시 실행

### 마이크가 제대로 선택되지 않는 경우

원인:
- 원하는 입력 장치 이름이 자동 탐지되지 않음

해결:
- 실행 시 콘솔에 출력되는 입력 장치 이름을 확인
- 해당 이름 일부를 `MIC_NAME`에 설정

### Arduino 연결 실패 메시지가 나오는 경우

원인:
- 포트 번호 불일치
- 보드가 연결되지 않음
- 다른 프로그램이 포트를 사용 중

해결:
- 장치 관리자에서 포트 번호 확인
- `.env`의 `ARDUINO_PORT` 수정
- Arduino IDE 시리얼 모니터 등 포트 점유 프로그램 종료

### STT 결과가 늦거나 실패하는 경우

원인:
- 인터넷 연결 불안정
- API 오류
- Groq 서버 응답 지연

해결:
- 네트워크 상태 확인
- API 키 유효성 확인
- 잠시 후 재시도

## 개선 아이디어

- 자막 로그 저장 기능
- GUI에서 마이크 선택 기능 추가
- 인식 결과 누적 히스토리 표시
- Arduino LCD 직접 출력
- VAD 정교화
- 예외 처리와 재시도 로직 강화

## 라이선스

별도 라이선스는 아직 지정되지 않았습니다.
