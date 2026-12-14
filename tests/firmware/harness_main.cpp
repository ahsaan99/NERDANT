#include "arduino_stub.h"
#include "../../firmware/nerdant_mega_mq135/nerdant_mega_mq135.ino"

int main() {
  setup();
  while (fake_ms < 200000UL) {  // 200 seconds of simulated run time
    loop();
    fake_ms += 50;
  }
  return 0;
}
