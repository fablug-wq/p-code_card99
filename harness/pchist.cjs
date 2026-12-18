// Debug: the last options.n executed PCs (with R0-R15 of WP >8380 at each)
// before the CPU first sets the cartridge-port GROM address options.target
// options.ts: the real card (js99er's p-code-card.ts) instead of a cartridge
// (or, with options.reg, before register options.reg of WP >8380 holds it).
// command({}) -> {hit: bool, hist: [[pc, wp, regs...], ...]}.
module.exports = function attach(ti, options) {
    const n = options.n || 200, target = options.target, hist = [];
    const cpu = ti.getCPU(), mem = ti.getMemory();
    let hi = null, hit = false;
    cpu.instructionExecuting().subscribe((pc) => {
        if (hit) return;
        const wp = cpu.getWp ? cpu.getWp() : (cpu.getWP ? cpu.getWP() : 0);
        const regs = [];
        for (let r = 0; r < 16; r++) regs.push(mem.getWord ? mem.getWord(wp + 2 * r) : 0);
        hist.push([pc, wp, ...regs]);
        if (hist.length > n) hist.shift();
        if (options.reg !== undefined && mem.getWord(0x8380 + 2 * options.reg) === target) hit = true;
    });
    const note = (w, c) => {
        if (hi === null) hi = w >> 8;
        else { if (((hi << 8) | (w >> 8)) === target && c.getPc() >= 0x2000) hit = true; hi = null; }
    };
    if (options.ts) {                 // the real card: its own GROM port
        const {PCodeCard} = require(options.ts);
        const card = new PCodeCard();
        const wr = card.writeMemoryMapped.bind(card);
        card.writeMemoryMapped = (addr, w, c) => { if (addr === 0x5FFE) note(w, c); wr(addr, w, c); };
        mem.registerPeripheralCard(card);
    } else {
        const orig = mem.writeGROM;
        mem.writeGROM = function (addr, w, c) {
            if ((addr & 0x9C02) === 0x9C02) note(w, c);
            return orig.call(this, addr, w, c);
        };
    }
    return {command: () => ({hit, hist})};
};
