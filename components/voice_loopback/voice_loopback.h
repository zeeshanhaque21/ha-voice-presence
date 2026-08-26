#pragma once

#include "esphome/components/microphone/microphone_source.h"
#include "esphome/components/speaker/speaker.h"
#include "esphome/components/switch/switch.h"
#include "esphome/core/component.h"
#include "esphome/core/helpers.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace esphome::voice_loopback {

class VoiceLoopback : public Component {
 public:
  void setup() override;
  void loop() override;

  void set_microphone_source(microphone::MicrophoneSource *microphone) { this->microphone_ = microphone; }
  void set_speaker(speaker::Speaker *speaker) { this->speaker_ = speaker; }
  void set_amplifier(switch_::Switch *amplifier) { this->amplifier_ = amplifier; }

  void start();
  void beep();

 protected:
  enum class State : uint8_t {
    IDLE,
    BEEP_WRITING,
    BEEP_DRAINING,
    RECORDING,
    WAITING_FOR_MICROPHONE,
    PLAYBACK_WRITING,
    PLAYBACK_DRAINING,
  };

  static constexpr uint32_t SAMPLE_RATE = 16000;
  static constexpr uint32_t RECORDING_SECONDS = 4;
  static constexpr size_t RECORDING_BYTES = SAMPLE_RATE * RECORDING_SECONDS * sizeof(int16_t);
  static constexpr uint32_t BEEP_SAMPLES = SAMPLE_RATE * 350 / 1000;

  void prepare_beep_(float volume);
  void begin_beep_(bool record_after_beep);
  void normalize_recording_();
  void begin_recording_();
  void begin_playback_();
  void write_audio_();
  void finish_();

  microphone::MicrophoneSource *microphone_{nullptr};
  speaker::Speaker *speaker_{nullptr};
  switch_::Switch *amplifier_{nullptr};

  State state_{State::IDLE};
  std::vector<uint8_t, RAMAllocator<uint8_t>> audio_{};
  size_t write_offset_{0};
  bool recording_full_{false};
  bool record_after_beep_{false};
};

}  // namespace esphome::voice_loopback
