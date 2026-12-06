"""Instruction-level oracle. Yield pin latch levels for each active clock.
The caller sends the synchronized level for that clock and receives the next
levels, or a (reply, fault) pair when the transaction finishes.
"""

def transaction(image, pins, data):
    pc = 0
    passes = 8
    while pc < len(image):
        sample = yield pins
        word = image[pc]
        if word == 0:
            return data, False
        pin = word & 3
        bit = 1 << pin
        if 0x20 <= word <= 0x27 or 0x40 <= word <= 0x43:
            high = (word & 4) if word < 0x40 else (data & 0x80)
            pins = (pins | bit) if high else (pins & ~bit)
        elif 0x60 <= word <= 0x63:
            data = (data * 2 + ((sample >> pin) & 1)) % 256
        elif 0x80 <= word <= 0x87:
            if passes == 0:
                break
            passes -= 1
            if passes:
                pc = word & 7
                continue
        elif 0xa0 <= word <= 0xa7:
            while bool(sample & bit) != bool(word & 4):
                sample = yield pins
        elif 0xc0 <= word <= 0xdf:
            for _ in range(word - 0xc0):
                yield pins
        else:
            break
        pc += 1
    return 0, True
