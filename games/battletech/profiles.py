"""Steam 20387569. Only the two exact stock images and pinned outputs are accepted."""
from dataclasses import dataclass
from struct import pack, unpack_from


@dataclass(frozen=True)
class Profile:
    name: str
    size: int
    root: int
    end: int
    table_ends: tuple
    field_rva: int
    counts: dict
    padding: int
    text_end: int
    cinema_bytes: int
    section_shift: int
    method_delta: int
    field_delta: int
    member_insert: int
    hashes: dict

    @property
    def stock(self):
        return self.hashes["restore"]

    def row(self, ref):
        # Only the targeted MethodDefs, all after the platform-specific imports.
        return ref + self.method_delta

    def entry(self, ref):
        return self.table_ends[1] + 18 * (self.row(ref) - 1)

    def header(self, data, ref):
        return unpack_from("<I", data, self.entry(ref))[0] - 0x1E00

    def member_op(self, op, ref):
        # The Windows MemberRef insertion is Marshal.PtrToStringUni.
        return pack("<BI", op, 0x0A000000 + ref + int(ref >= self.member_insert))

    def call(self, ref):
        return self.member_op(0x28, ref)

    def virtual(self, ref):
        return self.member_op(0x6F, ref)

    def field_op(self, op, ref):
        return pack("<BI", op, 0x04000000 + ref + self.field_delta)

    def load(self, ref):
        return b"\x02" + self.field_op(0x7B, ref)


# Keys are CLI actions. The three menu columns also retain the legacy blur mode.
BASES = ("restore", "install", "install-terrain", "install-both", "install-cinematics",
         "install-ultrawide-cinematics", "install-terrain-cinematics", "install-all")
MENU_MODES = ("fit", "blur", "blur-original")
RECOMMENDED = "install-all-blur"
OPTIONS = {}
for mask, base in enumerate(BASES):
    OPTIONS[base] = (mask, None)
    for mode in MENU_MODES:
        prefix = "install-menu" if not mask else base
        OPTIONS[f"{prefix}-{mode}"] = (mask, mode)


def checksums(rows):
    if len(rows) != len(OPTIONS) or len(set(rows)) != len(rows):
        raise ValueError("Incomplete checksum profile")
    return dict(zip(OPTIONS, rows))


STAGE2_HASH = "edfe1120529efa11f729f32bce4431b3b6a6a4f152010aceb6b912f993c8292f"

LINUX_HASHES = checksums([
    "6daa8365d6729bca4e4a5adc6072ffbdd9f29fa4a5e3a81b0885ecd4df0ecbc8",  # restore
    "fd0fc65e6750318f45383d2d20cff4c96979e8150aa6f08d60d98f46b6cb778e",  # install-menu-fit
    "fd0ec6c05c409826b8c856d174e7e1964fd4fd248755c9bf97e125a7b134364d",  # install-menu-blur
    "a6d51ba1f1b8d1a196fe3121f968992d7a90e4ae749df74de026bd7fdbb064ff",  # install-menu-blur-original
    "65ef7206e10d618fc2d24c66d6217925e68f43bf3c8f26cd6e50157abcce040e",  # install
    "d1de81f79208223285e1b5adddb1965c4291e4dc97072831ebb8a858d1f2409a",  # install-fit
    "849f4ac08c62e5f56e2086cf3ea74c959ae10febb70b2ae5df188dd24fcdd6b4",  # install-blur
    "2bd2c8aa42ae0868220bc6c9c132b0a26b6854570f705bbff43218f9c5889e7a",  # install-blur-original
    "0bd6bf0414ae51e0b74770a018dd0795c94fd27b8dd92517ee8ca2587ab16529",  # install-terrain
    "cd3c0f4260915c7beddbad4aeb6a7f2381ee81580ad646ebd615511f7d91d742",  # install-terrain-fit
    "7565fc7176aeade7769fc0b126e781e94e35c9925230ce6dba305160ebce6cf0",  # install-terrain-blur
    "f20fd6b526c863fb4b05cd6d7b699681d05a4f4973ef36261a86002f585a9696",  # install-terrain-blur-original
    "c7117bb929ae9a4c43ca73f3ba9b6b1c7004db9f750b67f08a85ad2bac305ac4",  # install-both
    "8753f676e579712e8a17234db2050a75335529d509836294c4aca7f8e915a20c",  # install-both-fit
    "1c996f4c07aeaeee29ad707daae8d2d1d2488905d8f393995c65ee8ef5598b06",  # install-both-blur
    "8ca1c518d65e023a4a12be60ebb0299a623f2f65878e0dba4d5ff4b44be0b372",  # install-both-blur-original
    "9557ecebd82e98cefb517602eb179dd96921d86bb4094c9d65ae841acbcb9972",  # install-cinematics
    "c8483109734119d9bb118ca6f19ce9aab7c310592b42c47fac34156ca1273771",  # install-cinematics-fit
    "2324815b566895903d92a89f4df12d9cce80bc64fc3c8ab168439e5f5df6bfb7",  # install-cinematics-blur
    "73d2db9d92f1e7c617b71c407210257f561b70455ffc6339cee00a3f30506710",  # install-cinematics-blur-original
    "858edd21b86ee6346427011ec808051208b222906858cccff1f6df0e6c7b5a10",  # install-ultrawide-cinematics
    "5cf7672bb7f66cd4261d3bcd78ddac55b470722cd1809a39343c155069894553",  # install-ultrawide-cinematics-fit
    "5db2859fb22b009807d4c49a4deaba53db247721914f6157d22366bec4724e25",  # install-ultrawide-cinematics-blur
    "f2a3fc613ea1d05269aee8fcd09c56f121d9bd6520827ce41851442c1b3b6e51",  # install-ultrawide-cinematics-blur-original
    "f62e306e655754aa93f9d6c5cadc82237a0e2b4bfe4d71bb8e6cb2aa5019454d",  # install-terrain-cinematics
    "c0f30e15f1e27b3e98849389838b27b92c3ddf011b8257f4b9b61ffeb9d9f48a",  # install-terrain-cinematics-fit
    "760c81861c55a1e01c5d659cfff119f1a0937115c27f04aed38cfe357fc21db2",  # install-terrain-cinematics-blur
    "28122dcd12fa94f98821c8b46d0309f36368455cc85fe1a8f5b7e4b64d8a18b1",  # install-terrain-cinematics-blur-original
    "2b38f41bccc18c907cf125028129bc7b4ed89afe3ebbbfbcb794d4930d9a61b5",  # install-all
    "9eb6d6ff390ecb139fe14bb240f98c2605f312b1da58647e78e2eb3afc91abee",  # install-all-fit
    "58a45eb0f16d5c3f96c77d4a4448d6eb1008b82808e58fb0434902df4f2627fd",  # install-all-blur
    "c65955169feca00224af22ac57192e1668391db4d64f72118fc14c3c229a4f95",  # install-all-blur-original
])

LINUX = Profile(
    "Linux", 13_601_792, 0x517BB4, 0xCE7204,
    (0x544316, 0x5C6BD6, 0x733CC4, 0x7E24B4, 0x88780C), 0x8F875E,
    {2: 8561, 4: 53472, 6: 83071, 8: 60480, 10: 17484, 17: 7457},
    0xCF84A0, 0xCF8600, 0x1C00, 0, 0, 0, 0x1000000, LINUX_HASHES)

WINDOWS_HASHES = checksums([
    "9eaa1b3a4dfd80ac03abd47097541e9883a4fa4d4021d877b9b8faa2d23c8b2d",  # restore
    "de4dc347685693f711b10c570d7a4b479545143e151848b36db92713c4a6ecf9",  # install-menu-fit
    "6448be572c05cf177f50575d6260996e3e017a2f8dafb3c3a9e6e798319ecc0c",  # install-menu-blur
    "09afa5b8989bc3678afb4ae7eea29876920d695b33ec747d1851e1f42f8044c9",  # install-menu-blur-original
    "2447bce7a6ce57697a445ddacb836e8a3fde69d603172665aad2dafa90ac887d",  # install
    "007258357e65c47e719fc8647d27b7fedeec24814a6e552cd808f7657c63247e",  # install-fit
    "424a789070d472ef867dbf0a4a662edbfefdafcb1212dc58c41c872bd003f61e",  # install-blur
    "5d54f49ffd52888b60a2d8693793fceeba17ad3419c69194ea20333de29dfabb",  # install-blur-original
    "6a2ccfddc3a9d5f20510685cdddf010499b6aa362160d6b4cddd570a4d64cea8",  # install-terrain
    "dd7ee0d0f6026445f1a66d62cf32f368d5497433d1075483b52525d096f52e33",  # install-terrain-fit
    "3fad46e94c6c0cd541aab0ea2e8dd01e0c0d688528225356338d9e5410e8ae2e",  # install-terrain-blur
    "2fd019f238c4d1593dbfb6b85b72823e7ce2d0b92c3eb4e924ec63cb76cd4f78",  # install-terrain-blur-original
    "77ea61e41d0f63d1d7e8348963a4f90aa69782b31dd8f07fd4d145045ebdedfa",  # install-both
    "2943ae566e23046f3f5f79b070ff5c1cd3cfa0ac82d07a544af7928628eabd82",  # install-both-fit
    "fe1b86ca5e517c07fd97d3ef4190ca541f730d4886c02a0503edc5f22d413f7a",  # install-both-blur
    "2771b14bc1e8207f4a5c472c67799f1750d3807bd0185464d2a61893bc923ddc",  # install-both-blur-original
    "fa83dabec30ef06901e463b085b2e7c1ca91a8b606ddfa06b262c7f3e3def604",  # install-cinematics
    "9e726de7cb2acec283f1683112ff7f4070279d57ec669a31b6573ab63a353946",  # install-cinematics-fit
    "99c1d5da1957f7a61759629af787e1dd1ea98ef42e03ddd9039e40d0de48b77f",  # install-cinematics-blur
    "3a003a07533f4f99a1b51ead01f49be50bb3efb89754c845ee64ed3ff3404df6",  # install-cinematics-blur-original
    "3580686f8dcd04b0bce36733c6533e7744bad114d4e98c61ad8a4c35f4bcf233",  # install-ultrawide-cinematics
    "9c5f1092890e961947ad5204cd7e3dc03740f7fa155918c93724905d604aebce",  # install-ultrawide-cinematics-fit
    "9b6de4aa0fa6d2864c2a658121c3c424d01474113e577a139d2da840db9182d5",  # install-ultrawide-cinematics-blur
    "71c241d2cfe72a69deb22608b68350ba2f0cb143215265f0c24eab3e08c5d5f5",  # install-ultrawide-cinematics-blur-original
    "d1e942b69646ea0515a0038d0c2b25e68b38764ea69d6a6998130c2edd9d79aa",  # install-terrain-cinematics
    "8b3a02b158b0de907142476befed7f57ae7be3ca44fd22a8bc3dffa11d31c672",  # install-terrain-cinematics-fit
    "8a106b01700b73788dbe71c6dd3e6e847089a1d538f309bff9c72cc189108756",  # install-terrain-cinematics-blur
    "630641c59d7c1f8220036eca07c875b75ca65aa6daed54815a64ff98ddf7554f",  # install-terrain-cinematics-blur-original
    "ed5a5b5112ac1959a77292a6cb9f60b26a7669765d52eaea39adab60e19fc87f",  # install-all
    "46fc829aefb8183bbc351770491c0e8ee0a294bbdb8c081a90412d419758b8a5",  # install-all-fit
    "ee0e5e62ef1c3efc8e2814c9c18e1baa6abf4ba35419ff1157dabdf20cc5e33f",  # install-all-blur
    "08cd4bd84e07492882d51b3bf0260d998d284c27075ed30ddc88ba255ae834dd",  # install-all-blur-original
])

WINDOWS = Profile(
    "Windows", 13_604_864, 0x517C58, 0xCE7DFC,
    (0x5443E2, 0x5C6CDE, 0x733FC4, 0x7E28B0, 0x887E88), 0x8F8F16,
    {2: 8563, 4: 53478, 6: 83099, 8: 60510, 10: 17485, 17: 7457},
    0xCF9098, 0xCF9200, 0x2000, 0x2000, 28, 6, 0x89F, WINDOWS_HASHES)

PROFILES = (LINUX, WINDOWS)
