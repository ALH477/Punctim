# SPDX-License-Identifier: LGPL-3.0-only
package DCF::SSTV;

# DCF-SSTV L2 framing — the Perl port of the canonical python/MCP/sstvlab_core.py.
#
# One still image (opaque bytes, <= 8188) is serialised into 1 + ceil(len/4)
# ordinary DeModFrame DATA frames. The framing bytes are pinned cross-language by
# Documentation/sstv_vectors.json (certified by t/sstv.t).
#
#   seq (u16) = image_id[15:11] (5 bits, 0..31) | frag_idx[10:0] (11 bits, 0..2047)
#   frag_idx == 0  descriptor : payload = [len_hi, len_lo, format_id, flags]
#   frag_idx 1..N data        : payload = bytes[(k-1)*4 .. +4], last frame zero-padded
#   frag_total = ceil(len / 4)  (<= 2047 => len <= 8188 bytes / image_id)
#
# Images larger than 8188 bytes chain app-side across image_ids with FLAG_MORE.
# Text (10-bit), game (5-bit) and sstv (11-bit) all ride DATA(0) with different seq
# splits; there is no in-band tag, so one dst channel hosts only one reassembler kind.

use strict;
use warnings;
use Exporter 'import';
use DCF::Frame qw(encode decode crc16 BROADCAST);

our $VERSION = '0.1.0';
our @EXPORT_OK = qw(packetize channel_id MAX_PAYLOAD MAX_FRAGS MAX_IMAGE_ID
                     FLAG_MORE FLAG_KEYFRAME FLAG_RELIABLE
                     FMT_RAW FMT_JPEG FMT_PNG FMT_WEBP FMT_RGB565);

use constant {
    FDATA     => 0,
    FRAG_BITS => 11,
};
use constant FRAG_MASK => (1 << FRAG_BITS) - 1;
use constant MAX_FRAGS => FRAG_MASK;
use constant {
    MAX_PAYLOAD   => MAX_FRAGS * 4,
    MAX_IMAGE_ID  => (1 << (16 - FRAG_BITS)) - 1,
    FLAG_MORE     => 0x01,
    FLAG_KEYFRAME => 0x02,
    FLAG_RELIABLE => 0x04,
    FMT_RAW       => 0,
    FMT_JPEG      => 1,
    FMT_PNG       => 2,
    FMT_WEBP      => 3,
    FMT_RGB565    => 4,
};

# Map a channel passphrase to its 16-bit rendezvous dst ("" => broadcast).
sub channel_id {
    my ($name) = @_;
    return BROADCAST unless defined $name && length $name;
    return crc16($name);
}

# Serialise one image (<= 8188 opaque bytes) into a list of 17-byte DATA frames:
# the descriptor first, then ceil(len/4) data frames.
sub packetize {
    my ($image, $image_id, $ts_us, $src, $dst, $format_id, $flags) = @_;
    $format_id = 0 unless defined $format_id;
    $flags     = 0 unless defined $flags;

    my $payload = defined $image ? $image : '';

    die "format_id must be u8\n"
        unless $format_id =~ /^\d+$/ && $format_id <= 255;
    die "flags must be u8\n"
        unless $flags =~ /^\d+$/ && $flags <= 255;
    die "image_id must be 0.." . MAX_IMAGE_ID . "\n"
        unless $image_id =~ /^\d+$/ && $image_id <= MAX_IMAGE_ID;
    die sprintf("image %dB exceeds %dB cap (chain across image_ids with FLAG_MORE)\n",
                length($payload), MAX_PAYLOAD)
        if length($payload) > MAX_PAYLOAD;

    my $len        = length($payload);
    my $frag_total = int(($len + 3) / 4);

    my @frames;
    my $desc_payload = pack('C C C C', ($len >> 8) & 0xFF, $len & 0xFF,
                            $format_id, $flags);
    push @frames, encode(type => FDATA, seq => ($image_id << FRAG_BITS),
                         src => $src, dst => $dst, payload => $desc_payload,
                         ts_us => $ts_us);

    for my $k (1 .. $frag_total) {
        my $chunk = substr($payload, ($k - 1) * 4, 4);
        $chunk .= "\0" x (4 - length($chunk));
        push @frames, encode(type => FDATA, seq => (($image_id << FRAG_BITS) | $k),
                             src => $src, dst => $dst, payload => $chunk,
                             ts_us => $ts_us);
    }
    return @frames;
}

# Stateful reassembler: handle_frame() returns a completed image as soon as its
# descriptor and every data fragment have arrived; finalize() reports the rest lost.
#
# Image event: { event => 'image', image_id, ts_us, src, dst, data, format_id, flags }
# Lost event:  { event => 'lost', image_id }
sub new {
    my ($class, %args) = @_;
    return bless {
        accept => $args{accept_dst},
        imgs   => {},
    }, $class;
}

sub handle_frame {
    my ($self, $frame) = @_;
    my $d = eval { decode($frame) };
    return () unless $d;
    return () unless $d->{type} == FDATA;
    return () if defined $self->{accept}
        && $d->{dst} != $self->{accept} && $d->{dst} != BROADCAST;

    my $seq      = $d->{seq};
    my $image_id = $seq >> FRAG_BITS;
    my $frag_idx = $seq & FRAG_MASK;
    my $body     = $d->{payload};

    my $e = $self->{imgs}{$image_id} //= { frags => {} };
    $e->{ts}  = $d->{ts_us};
    $e->{src} = $d->{src};
    $e->{dst} = $d->{dst};

    if ($frag_idx == 0) {
        if (!defined $e->{desc}) {
            my ($len_hi, $len_lo, $format_id, $flags) = unpack('C C C C', $body);
            my $len = ($len_hi << 8) | $len_lo;
            $e->{desc} = { len => $len, format_id => $format_id, flags => $flags,
                           frag_total => int(($len + 3) / 4) };
        }
    }
    elsif (!exists $e->{frags}{$frag_idx}) {
        $e->{frags}{$frag_idx} = $body;
    }

    return $self->_try_emit($image_id);
}

sub _try_emit {
    my ($self, $image_id) = @_;
    my $e = $self->{imgs}{$image_id};
    return () unless $e && defined $e->{desc};

    my $desc = $e->{desc};
    for my $k (1 .. $desc->{frag_total}) {
        return () unless exists $e->{frags}{$k};
    }
    my $raw = join '', map { $e->{frags}{$_} } 1 .. $desc->{frag_total};
    my $data = substr($raw, 0, $desc->{len});
    delete $self->{imgs}{$image_id};

    return {
        event     => 'image',
        image_id  => $image_id,
        ts_us     => $e->{ts},
        src       => $e->{src},
        dst       => $e->{dst},
        data      => $data,
        format_id => $desc->{format_id},
        flags     => $desc->{flags},
    };
}

sub finalize {
    my ($self) = @_;
    my @events = map { { event => 'lost', image_id => $_ } }
                 sort { $a <=> $b } keys %{ $self->{imgs} };
    %{ $self->{imgs} } = ();
    return @events;
}

# Self-certify on load: a multi-fragment round trip through the wire codec.
{
    my $img = "\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b" x 3;
    my @frames = packetize($img, 5, 4242, 0x00A1, 99, 1);
    my $r = __PACKAGE__->new(accept_dst => 99);
    my ($got);
    for my $f (@frames) {
        die "sstv frame must be a 17-byte DeModFrame\n"
            unless length($f) == 17 && ord(substr($f, 0, 1)) == 0xD3;
        my ($e) = $r->handle_frame($f);
        $got = $e if $e;
    }
    die "DCF::SSTV self-cert failed: image did not reassemble\n" unless $got;
    die "DCF::SSTV self-cert failed: data mismatch\n"
        unless $got->{data} eq $img && $got->{format_id} == 1 && $got->{src} == 0x00A1;
}

1;
