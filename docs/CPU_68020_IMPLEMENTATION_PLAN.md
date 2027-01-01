# CPU 68020 Support

HAS supports two CPU targets:

- `68000` is the default and preserves the original Amiga baseline.
- `68020` enables additional 68020 addressing and instruction forms.

Select the target with `--cpu`:

```bash
python3 -m hasc.cli program.has --cpu 68000 -o program-68000.s
python3 -m hasc.cli program.has --cpu 68020 -o program-68020.s
```

Assemble the matching output with `-m68000` or `-m68020`.

## Supported 68020 Features

- Scaled indexed addressing for supported array, pointer, and struct paths.
- Full-extension indexed displacements up to the 68020 operand range.
- `.w` index operands for compile-time constants that fit a signed 16-bit range.
- Native 32-bit signed and unsigned arithmetic lowering for `*`, `/`, and `%`.
- `extb.l` sign extension for signed byte values.
- Long branches where the PC-relative displacement exceeds 68020/68000 branch limits.
- Arbitrary-stride indexed addressing.
- Four-byte alignment for `long`/pointer data and BSS labels.

The default `68000` output remains unchanged unless a behavior change is
explicitly intended to affect it. 68020-only features are never silently added
to 68000 output.

## Unsupported or Limited Features

The following constructs are not supported by a 68020-specific lowering:

- Memory-indirect addressing.
- Runtime fixed-point arithmetic for a `q16` variable or expression type.
- 68020 bitfield instructions.
- Compiler-managed instruction-cache control or loop-head cache padding.
- 64-bit multiply/divide instructions.

Compile-time conversion of decimal literals to Q16.16 values is supported, but
it does not add a runtime fixed-point type.

## Validation

Validate code for both targets when changing addressing or instruction selection:

```bash
python3 -m hasc.cli examples/add.has --cpu 68000 -o /tmp/add-68000.s
python3 -m hasc.cli examples/add.has --cpu 68020 -o /tmp/add-68020.s
vasmm68k_mot -m68000 -Fhunkexe -o /tmp/add-68000.o /tmp/add-68000.s
vasmm68k_mot -m68020 -Fhunkexe -o /tmp/add-68020.o /tmp/add-68020.s
```
