import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import microphone, speaker, switch
from esphome.const import CONF_ID, CONF_MICROPHONE, CONF_SPEAKER

CONF_AMPLIFIER = "amplifier"

voice_loopback_ns = cg.esphome_ns.namespace("voice_loopback")
VoiceLoopback = voice_loopback_ns.class_("VoiceLoopback", cg.Component)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(VoiceLoopback),
        cv.Required(CONF_MICROPHONE): microphone.microphone_source_schema(
            min_bits_per_sample=16,
            max_bits_per_sample=16,
            min_channels=1,
            max_channels=1,
        ),
        cv.Required(CONF_SPEAKER): cv.use_id(speaker.Speaker),
        cv.Required(CONF_AMPLIFIER): cv.use_id(switch.Switch),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    mic_source = await microphone.microphone_source_to_code(config[CONF_MICROPHONE])
    spkr = await cg.get_variable(config[CONF_SPEAKER])
    amplifier = await cg.get_variable(config[CONF_AMPLIFIER])

    cg.add(var.set_microphone_source(mic_source))
    cg.add(var.set_speaker(spkr))
    cg.add(var.set_amplifier(amplifier))
