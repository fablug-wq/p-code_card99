// Records which RAM words the CPU reads or writes: scratchpad >8300->83FF
// and low memory >2000->3FFF. command({}) -> {w: [...], r: [...]} (word addresses).
module.exports = function attach(ti, options) {
    const mem = ti.getMemory(), W = new Set(), R = new Set();
    const ow = mem.writeWord, or = mem.readWord;
    const want = a => (a >= 0x8300 && a < 0x8400) || (a >= 0x2000 && a < 0x4000);
    mem.writeWord = function (addr, w, cpu) { if (want(addr & 0xFFFE)) W.add(addr & 0xFFFE); return ow.call(this, addr, w, cpu); };
    mem.readWord = function (addr, cpu) { if (want(addr & 0xFFFE)) R.add(addr & 0xFFFE); return or.call(this, addr, cpu); };
    if (options.ts) {
        const {PCodeCard} = require(options.ts);
        mem.registerPeripheralCard(new PCodeCard());
    }
    return {command: () => ({w: [...W], r: [...R]})};
};
