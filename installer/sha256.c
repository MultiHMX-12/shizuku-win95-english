/* sha256.exe FILE HASH: exit 0 if FILE's SHA-256 is HASH (hex), 1 if not, 2 on errors.
 * Checks the installer's downloads (Windows' certutil isn't everywhere, e.g. Wine). */
#include <windows.h>
#include <bcrypt.h>
#include <stdio.h>
#include <wchar.h>

int wmain(int argc, wchar_t **argv)
{
    if (argc != 3)
        return 2;
    FILE *f = _wfopen(argv[1], L"rb");
    if (!f)
        return 2;
    BCRYPT_ALG_HANDLE alg;
    BCRYPT_HASH_HANDLE h;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) ||
        BCryptCreateHash(alg, &h, NULL, 0, NULL, 0, 0))
        return 2;
    static unsigned char buf[1 << 20];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0)
        BCryptHashData(h, buf, (ULONG)n, 0);
    fclose(f);
    unsigned char d[32];
    BCryptFinishHash(h, d, 32, 0);
    wchar_t hex[65];
    for (int i = 0; i < 32; i++)
        swprintf(hex + 2 * i, 3, L"%02x", d[i]);
    return _wcsicmp(hex, argv[2]) ? 1 : 0;
}
