#include "wake_beep.h"

#include "esphome/components/audio/audio.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include <cmath>

namespace esphome::wake_beep {

static const char *const TAG = "wake_beep";

void WakeBeep::play() {
  if (this->state_ != State::IDLE) {
    ESP_LOGW(TAG, "Wake beep is already playing");
    return;
  }

  this->prepare_audio_();
  this->write_offset_ = 0;
  this->speaker_->set_audio_stream_info(audio::AudioStreamInfo(16, 1, SAMPLE_RATE));
  this->state_ = State::WRITING;
  ESP_LOGI(TAG, "Writing %u-byte wake beep", static_cast<unsigned>(this->audio_.size()));
}

void WakeBeep::prepare_audio_() {
  this->audio_.resize(BEEP_SAMPLES * sizeof(int16_t));
  auto *samples = reinterpret_cast<int16_t *>(this->audio_.data());
  constexpr float frequency = 880.0f;
  constexpr float amplitude = 22000.0f;
  constexpr uint32_t fade_samples = SAMPLE_RATE * 8 / 1000;

  for (uint32_t i = 0; i < BEEP_SAMPLES; i++) {
    float envelope = 1.0f;
    if (i < fade_samples) {
      envelope = static_cast<float>(i) / fade_samples;
    } else if (i >= BEEP_SAMPLES - fade_samples) {
      envelope = static_cast<float>(BEEP_SAMPLES - i - 1) / fade_samples;
    }
    samples[i] = static_cast<int16_t>(amplitude * envelope *
                                      sinf(2.0f * static_cast<float>(M_PI) * frequency * i / SAMPLE_RATE));
  }
}

void WakeBeep::finish_() {
  ESP_LOGI(TAG, "Wake beep complete: wrote all %u bytes", static_cast<unsigned>(this->write_offset_));
  this->audio_.clear();
  this->write_offset_ = 0;
  this->state_ = State::IDLE;
}

void WakeBeep::loop() {
  switch (this->state_) {
    case State::IDLE:
      break;

    case State::WRITING: {
      const size_t remaining = this->audio_.size() - this->write_offset_;
      const size_t written = this->speaker_->play(this->audio_.data() + this->write_offset_, remaining, 0);
      this->write_offset_ += written;
      if (this->write_offset_ >= this->audio_.size()) {
        this->speaker_->finish();
        this->state_ = State::DRAINING;
      }
      break;
    }

    case State::DRAINING:
      if (this->speaker_->is_stopped()) {
        this->settle_started_at_ = millis();
        this->state_ = State::SETTLING;
      }
      break;

    case State::SETTLING:
      if (millis() - this->settle_started_at_ >= OUTPUT_SETTLE_MS)
        this->finish_();
      break;
  }
}

}  // namespace esphome::wake_beep
