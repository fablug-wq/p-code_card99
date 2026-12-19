// Debug: every GROM address the CPU sets on the console port (>9C02), with
// the PC and the bank, once command({on: true}) is sent; the last options.n.
// command({}) -> {log: ["pc:address", ...]}.
module.exports = function attach(ti, options) {
    const n = options.n || 20000, log = [];
    let hi = null, on = false;
    const mem = ti.getMemory(), orig = mem.writeGROM;
    mem.writeGROM = function (addr, w, cpu) {
        if (on && (addr & 0x9C02) === 0x9C02 && cpu.getPc() >= (options.min || 0)) {
            if (hi === null) hi = w >> 8;
            else { log.push(cpu.getPc().toString(16) + ':' + ((hi << 8) | (w >> 8)).toString(16)); if (log.length > n) log.shift(); hi = null; }
        }
        return orig.call(this, addr, w, cpu);
    };
    return {command: (c) => { if (c.on !== undefined) on = c.on; return {log}; }};
};
