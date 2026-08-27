#pragma once

#include "esphome/components/speaker/speaker.h"
#include "esphome/core/component.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace esphome::wake_beep {

class WakeBeep : public Component {
 public:
  void loop() override;

  void set_speaker(speaker::Speaker *speaker) { this->speaker_ = speaker; }

  void play();
  bool is_playing() const { return this->state_ != State::IDLE; }

 protected:
  enum class State : uint8_t { IDLE, WRITING, DRAINING, SETTLING };

  static constexpr uint32_t SAMPLE_RATE = 48000;
  static constexpr uint32_t BEEP_DURATION_MS = 120;
  static constexpr uint32_t OUTPUT_SETTLE_MS = 150;
  static constexpr size_t BEEP_SAMPLES = SAMPLE_RATE * BEEP_DURATION_MS / 1000;

  void prepare_audio_();
  void finish_();

  speaker::Speaker *speaker_{nullptr};
  State state_{State::IDLE};
  std::vector<uint8_t> audio_{};
  size_t write_offset_{0};
  uint32_t settle_started_at_{0};
};

}  // namespace esphome::wake_beep
