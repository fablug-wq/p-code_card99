// Logs the CPU writes to the cartridge space (>6000->7FFF): on FinalGROM99
// every such write selects a ROM bank. command({}) -> {writes: [...]}:
// "pc addr value", the first 200 different ones.
module.exports = function attach(ti, options) {
    const mem = ti.getMemory();
    const orig = mem.writeCartridge;
    const seen = new Map();
    mem.writeCartridge = function (addr, w, cpu) {
        const k = cpu.getPc().toString(16) + ' ' + addr.toString(16) + ' ' + w.toString(16);
        if (seen.size < 200 || seen.has(k)) seen.set(k, (seen.get(k) || 0) + 1);
        return orig.call(this, addr, w, cpu);
    };
    return {command: () => ({writes: [...seen].map(([k, n]) => k + ' x' + n)})};
};
