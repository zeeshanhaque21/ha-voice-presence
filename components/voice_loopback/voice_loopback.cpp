#include "voice_loopback.h"

#include "esphome/components/audio/audio.h"
#include "esphome/core/log.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace esphome::voice_loopback {

static const char *const TAG = "voice_loopback";

void VoiceLoopback::setup() {
  this->audio_.reserve(RECORDING_BYTES);
  this->microphone_->add_data_callback([this](const std::vector<uint8_t> &data) {
    if (this->state_ != State::RECORDING || this->recording_full_)
      return;

    const size_t remaining = RECORDING_BYTES - this->audio_.size();
    const size_t copy_size = std::min(remaining, data.size());
    this->audio_.insert(this->audio_.end(), data.begin(), data.begin() + copy_size);
    if (this->audio_.size() >= RECORDING_BYTES)
      this->recording_full_ = true;
  });
}

void VoiceLoopback::start() {
  this->begin_beep_(true);
}

void VoiceLoopback::beep() {
  this->begin_beep_(false);
}

void VoiceLoopback::begin_beep_(bool record_after_beep) {
  if (this->state_ != State::IDLE) {
    ESP_LOGW(TAG, "Audio test is already running");
    return;
  }

  ESP_LOGI(TAG, record_after_beep ? "Starting beep, four-second recording, and replay test"
                                  : "Playing listening beep at 25%% volume");
  this->record_after_beep_ = record_after_beep;
  this->recording_full_ = false;
  this->write_offset_ = 0;
  this->prepare_beep_(record_after_beep ? 1.0f : 0.25f);
  this->speaker_->set_audio_stream_info(audio::AudioStreamInfo(16, 1, SAMPLE_RATE));
  this->amplifier_->turn_on();
  this->state_ = State::BEEP_WRITING;
}

void VoiceLoopback::prepare_beep_(float volume) {
  this->audio_.resize(BEEP_SAMPLES * sizeof(int16_t));
  auto *samples = reinterpret_cast<int16_t *>(this->audio_.data());
  const float amplitude = 12000.0f * std::clamp(volume, 0.0f, 1.0f);
  constexpr float frequency = 880.0f;
  for (uint32_t i = 0; i < BEEP_SAMPLES; i++) {
    samples[i] = static_cast<int16_t>(amplitude * sinf(2.0f * static_cast<float>(M_PI) * frequency * i / SAMPLE_RATE));
  }
}

void VoiceLoopback::begin_recording_() {
  this->amplifier_->turn_off();
  this->audio_.clear();
  this->recording_full_ = false;
  this->microphone_->start();
  this->state_ = State::RECORDING;
  ESP_LOGI(TAG, "Beep complete - recording now");
}

void VoiceLoopback::normalize_recording_() {
  if (this->audio_.size() < sizeof(int16_t))
    return;

  auto *samples = reinterpret_cast<int16_t *>(this->audio_.data());
  const size_t sample_count = this->audio_.size() / sizeof(int16_t);
  int32_t peak = 0;
  for (size_t i = 0; i < sample_count; i++)
    peak = std::max(peak, std::abs(static_cast<int32_t>(samples[i])));

  if (peak < 32) {
    ESP_LOGW(TAG, "Recording is effectively silent (peak=%d)", static_cast<int>(peak));
    return;
  }

  const float gain = std::min(8.0f, 28000.0f / static_cast<float>(peak));
  for (size_t i = 0; i < sample_count; i++) {
    const int32_t scaled = static_cast<int32_t>(samples[i] * gain);
    samples[i] = static_cast<int16_t>(std::clamp<int32_t>(scaled, -32768, 32767));
  }
  ESP_LOGI(TAG, "Captured %u bytes, peak=%d, replay gain=%.2f", static_cast<unsigned>(this->audio_.size()),
           static_cast<int>(peak), gain);
}

void VoiceLoopback::begin_playback_() {
  this->normalize_recording_();
  this->write_offset_ = 0;
  this->speaker_->set_audio_stream_info(audio::AudioStreamInfo(16, 1, SAMPLE_RATE));
  this->amplifier_->turn_on();
  this->state_ = State::PLAYBACK_WRITING;
  ESP_LOGI(TAG, "Replaying recording");
}

void VoiceLoopback::write_audio_() {
  if (this->write_offset_ >= this->audio_.size())
    return;

  const size_t written = this->speaker_->play(this->audio_.data() + this->write_offset_,
                                               this->audio_.size() - this->write_offset_, 0);
  this->write_offset_ += written;
}

void VoiceLoopback::finish_() {
  this->amplifier_->turn_off();
  this->audio_.clear();
  this->write_offset_ = 0;
  this->state_ = State::IDLE;
  ESP_LOGI(TAG, "Loopback test complete");
}

void VoiceLoopback::loop() {
  switch (this->state_) {
    case State::IDLE:
      break;

    case State::BEEP_WRITING:
      this->write_audio_();
      if (this->write_offset_ >= this->audio_.size()) {
        this->speaker_->finish();
        this->state_ = State::BEEP_DRAINING;
      }
      break;

    case State::BEEP_DRAINING:
      if (this->speaker_->is_stopped()) {
        if (this->record_after_beep_)
          this->begin_recording_();
        else
          this->finish_();
      }
      break;

    case State::RECORDING:
      if (this->recording_full_) {
        this->microphone_->stop();
        this->state_ = State::WAITING_FOR_MICROPHONE;
      }
      break;

    case State::WAITING_FOR_MICROPHONE:
      if (this->microphone_->is_stopped())
        this->begin_playback_();
      break;

    case State::PLAYBACK_WRITING:
      this->write_audio_();
      if (this->write_offset_ >= this->audio_.size()) {
        this->speaker_->finish();
        this->state_ = State::PLAYBACK_DRAINING;
      }
      break;

    case State::PLAYBACK_DRAINING:
      if (this->speaker_->is_stopped())
        this->finish_();
      break;
  }
}

}  // namespace esphome::voice_loopback
