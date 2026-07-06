void setup() {
  // 파이썬과 통신할 속도를 설정합니다. (9600 bps)
  Serial.begin(9600); 
  Serial.println("Arduino Ready. Waiting for Subtitles...");
}

void loop() {
  // 파이썬으로부터 데이터가 들어왔는지 확인
  if (Serial.available() > 0) {
    // 줄바꿈 문자('\n')를 만날 때까지 문자열을 읽음
    String subtitle = Serial.readStringUntil('\n');
    
    // 읽어온 자막을 시리얼 모니터에 출력
    Serial.print("[자막 수신]: ");
    Serial.println(subtitle);
    
    // (옵션) 만약 I2C LCD가 연결되어 있다면 여기에 lcd.print(subtitle); 등을 추가할 수 있습니다.
  }
}