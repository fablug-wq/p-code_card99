// GRAM: the cartridge's GROMs take writes (FinalGROM99's GRAM mode, header
// byte 3 = 'G'). js99er has it as a setting; this card only turns it on.
module.exports = function attach(ti, options) {
    ti.getMemory().settings.setGRAMEnabled(true);
    return {command: () => ({gram: ti.getMemory().settings.isGRAMEnabled()})};
};
