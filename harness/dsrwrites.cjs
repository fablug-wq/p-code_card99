// Debug: CPU writes to the DSR space >4000->5FFF (an always-mapped DSR RAM,
// like APEDSK99's, would take them): {"pc:addr": count}.
module.exports = function attach(ti, options) {
    const mem = ti.getMemory(), ow = mem.writeWord, seen = {};
    mem.writeWord = function (addr, w, cpu) {
        if (addr >= 0x4000 && addr < 0x6000) {
            const k = cpu.getPc().toString(16) + ':' + addr.toString(16);
            seen[k] = (seen[k] || 0) + 1;
        }
        return ow.call(this, addr, w, cpu);
    };
    return {command: () => ({seen})};
};
