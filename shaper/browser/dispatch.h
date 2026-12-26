// Browser target of WAMR's 32-bit native call adapter. WebAssembly checks
// call_indirect signatures including the return type. The assembly-style
// void trampoline cannot carry an i32 result. Only the HarfBuzz imports used
// by this font are enabled here, all i32 words plus the execution environment.
static bool invoke_hb(GenericFunctionPointer fn, const WASMFuncType *type,
                      uint32 *a, uint32 n, uint32 *result) {
  if (type->result_count > 1 || n != 1u + type->param_count)
    return false;
  for (unsigned i = 0; i < type->param_count + type->result_count; i++)
    if (type->types[i] != VALUE_TYPE_I32)
      return false;

  if (!type->result_count) {
    switch (n) {
    case 2:
      ((void (*)(uint32, uint32))fn)(a[0], a[1]);
      break;
    case 3:
      ((void (*)(uint32, uint32, uint32))fn)(a[0], a[1], a[2]);
      break;
    default:
      return false;
    }
  } else {
    switch (n) {
    case 2:
      *result = ((uint32 (*)(uint32, uint32))fn)(a[0], a[1]);
      break;
    case 3:
      *result = ((uint32 (*)(uint32, uint32, uint32))fn)(a[0], a[1], a[2]);
      break;
    case 4:
      *result = ((uint32 (*)(uint32, uint32, uint32, uint32))fn)(a[0], a[1],
                                                                 a[2], a[3]);
      break;
    default:
      return false;
    }
  }
  return true;
}
