/*!
    SHA-256 as FIPS 180-4 defines it, for the symbol names of erratum E11 and the content
    hash of Section 8.11 (decision 0006).
*/

const ROUND_CONSTANTS: [u32; 64] = [
    0x428a_2f98,
    0x7137_4491,
    0xb5c0_fbcf,
    0xe9b5_dba5,
    0x3956_c25b,
    0x59f1_11f1,
    0x923f_82a4,
    0xab1c_5ed5,
    0xd807_aa98,
    0x1283_5b01,
    0x2431_85be,
    0x550c_7dc3,
    0x72be_5d74,
    0x80de_b1fe,
    0x9bdc_06a7,
    0xc19b_f174,
    0xe49b_69c1,
    0xefbe_4786,
    0x0fc1_9dc6,
    0x240c_a1cc,
    0x2de9_2c6f,
    0x4a74_84aa,
    0x5cb0_a9dc,
    0x76f9_88da,
    0x983e_5152,
    0xa831_c66d,
    0xb003_27c8,
    0xbf59_7fc7,
    0xc6e0_0bf3,
    0xd5a7_9147,
    0x06ca_6351,
    0x1429_2967,
    0x27b7_0a85,
    0x2e1b_2138,
    0x4d2c_6dfc,
    0x5338_0d13,
    0x650a_7354,
    0x766a_0abb,
    0x81c2_c92e,
    0x9272_2c85,
    0xa2bf_e8a1,
    0xa81a_664b,
    0xc24b_8b70,
    0xc76c_51a3,
    0xd192_e819,
    0xd699_0624,
    0xf40e_3585,
    0x106a_a070,
    0x19a4_c116,
    0x1e37_6c08,
    0x2748_774c,
    0x34b0_bcb5,
    0x391c_0cb3,
    0x4ed8_aa4a,
    0x5b9c_ca4f,
    0x682e_6ff3,
    0x748f_82ee,
    0x78a5_636f,
    0x84c8_7814,
    0x8cc7_0208,
    0x90be_fffa,
    0xa450_6ceb,
    0xbef9_a3f7,
    0xc671_78f2,
];

const INITIAL_STATE: [u32; 8] =
    [0x6a09_e667, 0xbb67_ae85, 0x3c6e_f372, 0xa54f_f53a, 0x510e_527f, 0x9b05_688c, 0x1f83_d9ab, 0x5be0_cd19];

const BLOCK_BYTES: usize = 64;

/// The message length that padding appends, in bytes (FIPS 180-4, Section 5.1.1).
const LENGTH_FIELD_BYTES: usize = 8;

/// The byte that starts the padding: a one bit followed by seven zero bits.
const PADDING_START: u8 = 0x80;

/// The length of a digest in bytes.
pub const DIGEST_BYTES: usize = 32;

/// An incremental SHA-256 computation.
#[derive(Clone, Debug)]
pub struct Sha256 {
    state: [u32; 8],
    pending: [u8; BLOCK_BYTES],
    pending_length: usize,
    total_bytes: u64,
}

impl Default for Sha256 {
    fn default() -> Self {
        Self::new()
    }
}

impl Sha256 {
    pub fn new() -> Self {
        Self { state: INITIAL_STATE, pending: [0; BLOCK_BYTES], pending_length: 0, total_bytes: 0 }
    }

    pub fn update(&mut self, mut bytes: &[u8]) {
        self.total_bytes = self.total_bytes.wrapping_add(bytes.len() as u64);
        if self.pending_length > 0 {
            let taken = (BLOCK_BYTES - self.pending_length).min(bytes.len());
            self.pending[self.pending_length..self.pending_length + taken].copy_from_slice(&bytes[..taken]);
            self.pending_length += taken;
            bytes = &bytes[taken..];
            if self.pending_length < BLOCK_BYTES {
                return;
            }
            let block = self.pending;
            self.compress(&block);
            self.pending_length = 0;
        }
        let (blocks, rest) = bytes.as_chunks::<BLOCK_BYTES>();
        for block in blocks {
            self.compress(block);
        }
        self.pending[..rest.len()].copy_from_slice(rest);
        self.pending_length = rest.len();
    }

    /**
        Pads the message as FIPS 180-4, Section 5.1.1, specifies: a one bit, zero bits up to
        the last eight bytes of a block, and the length of the message in bits.
    */
    pub fn finish(mut self) -> [u8; DIGEST_BYTES] {
        let bit_length = self.total_bytes.wrapping_mul(8);
        let space = BLOCK_BYTES - LENGTH_FIELD_BYTES;
        let padding_length = if self.pending_length < space {
            space - self.pending_length
        } else {
            space + BLOCK_BYTES - self.pending_length
        };
        let mut tail = vec![0u8; padding_length];
        tail[0] = PADDING_START;
        tail.extend_from_slice(&bit_length.to_be_bytes());
        self.update(&tail);
        debug_assert_eq!(self.pending_length, 0, "padding fills the last block");
        let mut digest = [0u8; DIGEST_BYTES];
        let (words, _) = digest.as_chunks_mut::<4>();
        for (chunk, word) in words.iter_mut().zip(self.state) {
            *chunk = word.to_be_bytes();
        }
        digest
    }

    /**
        One application of the compression function of FIPS 180-4, Section 6.2.2, whose
        eight working variables the standard names a to h.
    */
    #[allow(clippy::many_single_char_names)]
    fn compress(&mut self, block: &[u8; BLOCK_BYTES]) {
        let mut schedule = [0u32; 64];
        let (words, _) = block.as_chunks::<4>();
        for (word, bytes) in schedule.iter_mut().zip(words) {
            *word = u32::from_be_bytes(*bytes);
        }
        for index in 16..64 {
            let early = schedule[index - 15];
            let late = schedule[index - 2];
            let sigma0 = early.rotate_right(7) ^ early.rotate_right(18) ^ (early >> 3);
            let sigma1 = late.rotate_right(17) ^ late.rotate_right(19) ^ (late >> 10);
            schedule[index] =
                schedule[index - 16].wrapping_add(sigma0).wrapping_add(schedule[index - 7]).wrapping_add(sigma1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = self.state;
        for (constant, word) in ROUND_CONSTANTS.iter().zip(schedule) {
            let sum1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let choice = (e & f) ^ (!e & g);
            let first = h.wrapping_add(sum1).wrapping_add(choice).wrapping_add(*constant).wrapping_add(word);
            let sum0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let majority = (a & b) ^ (a & c) ^ (b & c);
            let second = sum0.wrapping_add(majority);
            h = g;
            g = f;
            f = e;
            e = d.wrapping_add(first);
            d = c;
            c = b;
            b = a;
            a = first.wrapping_add(second);
        }
        for (state, value) in self.state.iter_mut().zip([a, b, c, d, e, f, g, h]) {
            *state = state.wrapping_add(value);
        }
    }
}

/// The SHA-256 digest of a byte string.
pub fn digest(bytes: &[u8]) -> [u8; DIGEST_BYTES] {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    hasher.finish()
}

/// Lowercase hexadecimal digits of a byte string.
pub fn hexadecimal(bytes: &[u8]) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut text = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        text.push(char::from(DIGITS[usize::from(byte >> 4)]));
        text.push(char::from(DIGITS[usize::from(byte & 0x0f)]));
    }
    text
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hex_digest(bytes: &[u8]) -> String {
        hexadecimal(&digest(bytes))
    }

    /// The test vectors of FIPS 180-4's example computations.
    #[test]
    fn matches_the_standard_vectors() {
        assert_eq!(hex_digest(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(hex_digest(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(
            hex_digest(b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"),
            "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
        );
    }

    #[test]
    fn one_million_letters() {
        let mut hasher = Sha256::new();
        let chunk = [b'a'; 1000];
        for _ in 0..1000 {
            hasher.update(&chunk);
        }
        assert_eq!(hexadecimal(&hasher.finish()), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
    }

    #[test]
    fn incremental_updates_match_one_update() {
        let bytes: Vec<u8> = (0..=255u8).cycle().take(1000).collect();
        for split in [0, 1, 55, 56, 63, 64, 65, 127, 128, 999, 1000] {
            let mut hasher = Sha256::new();
            hasher.update(&bytes[..split]);
            hasher.update(&bytes[split..]);
            assert_eq!(hasher.finish(), digest(&bytes), "split at {split}");
        }
    }

    /// The content-hash test vector of Section 8.11.
    #[test]
    fn matches_the_content_hash_vector_of_section_8_11() {
        let files: [(&str, &[u8]); 2] = [
            ("huros.toml", b"[package]\nname = \"hello\"\nversion = \"1.0.0\"\n"),
            ("source/main.huros", b"function main()\n    print(\"hello\")\n"),
        ];
        let mut hasher = Sha256::new();
        let mut length = 0;
        for (path, content) in files {
            hasher.update(path.as_bytes());
            hasher.update(&[0]);
            hasher.update(&(content.len() as u64).to_le_bytes());
            hasher.update(content);
            length += path.len() + 1 + 8 + content.len();
        }
        assert_eq!(length, 123);
        assert_eq!(
            format!("sha256:{}", hexadecimal(&hasher.finish())),
            "sha256:8f46a10da0417f288605f7d9b22dd26adb55fe21d0f121adac2dcb060bbcb44f"
        );
    }
}
