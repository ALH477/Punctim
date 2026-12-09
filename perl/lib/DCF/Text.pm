# SPDX-License-Identifier: LGPL-3.0-only
package DCF::Text;

# DCF-Text L2 framing — the Perl port of the canonical python/MCP/textlab_core.py.
#
# One UTF-8 message is serialised into 1 + ceil(len/4) ordinary DeModFrame DATA
# frames. The framing bytes are pinned cross-language by
# Documentation/text_vectors.json (certified by t/text.t).
#
#   seq (u16) = packet_id[15:10] (6 bits, 0..63) | frag_idx[9:0] (10 bits, 0..1023)
#   frag_idx == 0  descriptor : payload = [len_hi, len_lo, flags, reserved]
#   frag_idx 1..N data        : payload = utf8[(k-1)*4 .. +4], last frame zero-padded
#   frag_total = ceil(len / 4)  (<= 1023 => len <= 4092 bytes / message)
#
# Text and game both ride DATA(0) but split seq differently (text 10-bit frag
# index, game 5-bit); there is no in-band tag, so one dst channel must host only
# one reassembler kind.

use strict;
use warnings;
use Exporter 'import';
use DCF::Frame qw(encode decode crc16 BROADCAST);

our $VERSION = '0.1.0';
our @EXPORT_OK = qw(packetize channel_id MAX_PAYLOAD MAX_FRAGS MAX_PACKET_ID
                     FLAG_AGENT FLAG_MORE FLAG_RELIABLE);

use constant {
    FDATA     => 0,
    FRAG_BITS => 10,
};
use constant FRAG_MASK => (1 << FRAG_BITS) - 1;
use constant MAX_FRAGS => FRAG_MASK;
use constant {
    MAX_PAYLOAD   => MAX_FRAGS * 4,
    MAX_PACKET_ID => (1 << (16 - FRAG_BITS)) - 1,
    FLAG_AGENT     => 0x01,
    FLAG_MORE     => 0x02,
    FLAG_RELIABLE => 0x04,
};

# Map a channel passphrase to its 16-bit rendezvous dst ("" => broadcast).
sub channel_id {
    my ($name) = @_;
    return BROADCAST unless defined $name && length $name;
    return crc16($name);
}

# Serialise one message (<= 4092 bytes of UTF-8) into a list of 17-byte DATA
# frames: the descriptor first, then ceil(len/4) data frames.
sub packetize {
    my ($text, $packet_id, $ts_us, $src, $dst, $flags) = @_;
    $flags = 0 unless defined $flags;

    my $payload = defined $text ? $text : '';
    utf8::downgrade($payload)
        or die "message must be byte (UTF-8) string, not wide characters\n";

    die "flags must be u8\n"
        unless $flags =~ /^\d+$/ && $flags >= 0 && $flags <= 255;
    die "packet_id must be 0.." . MAX_PACKET_ID . "\n"
        unless $packet_id =~ /^\d+$/ && $packet_id <= MAX_PACKET_ID;
    die sprintf("message %dB exceeds %dB cap (split into multiple messages)\n",
                length($payload), MAX_PAYLOAD)
        if length($payload) > MAX_PAYLOAD;

    my $len        = length($payload);
    my $frag_total = int(($len + 3) / 4);

    my @frames;
    my $desc_payload = pack('C C C C', ($len >> 8) & 0xFF, $len & 0xFF, $flags, 0);
    push @frames, encode(type => FDATA, seq => ($packet_id << FRAG_BITS),
                         src => $src, dst => $dst, payload => $desc_payload,
                         ts_us => $ts_us);

    for my $k (1 .. $frag_total) {
        my $chunk = substr($payload, ($k - 1) * 4, 4);
        $chunk .= "\0" x (4 - length($chunk));
        push @frames, encode(type => FDATA, seq => (($packet_id << FRAG_BITS) | $k),
                             src => $src, dst => $dst, payload => $chunk,
                             ts_us => $ts_us);
    }
    return @frames;
}

# Stateful reassembler: push() returns completed messages as they arrive;
# finalize() reports still-incomplete messages as lost.
#
# new([accept_dst => $dst]) — undef accepts every channel, otherwise only
# $dst and the broadcast channel.
#
# Message event: { event => 'message', packet_id, ts_us, src, dst, text, flags }
# Lost event:    { event => 'lost', packet_id }
sub new {
    my ($class, %args) = @_;
    return bless {
        accept => $args{accept_dst},
        pkts   => {},
    }, $class;
}

sub handle_frame {
    my ($self, $frame) = @_;
    my $d = eval { decode($frame) };
    return () unless $d;
    return () unless $d->{type} == FDATA;
    return () if defined $self->{accept}
        && $d->{dst} != $self->{accept} && $d->{dst} != BROADCAST;

    my $seq       = $d->{seq};
    my $packet_id = $seq >> FRAG_BITS;
    my $frag_idx  = $seq & FRAG_MASK;
    my $body      = $d->{payload};

    my $e = $self->{pkts}{$packet_id} //= { frags => {} };
    $e->{ts}  = $d->{ts_us};
    $e->{src} = $d->{src};
    $e->{dst} = $d->{dst};

    if ($frag_idx == 0) {
        if (!defined $e->{desc}) {
            my ($len_hi, $len_lo, $flags) = unpack('C C C', $body);
            my $len = ($len_hi << 8) | $len_lo;
            $e->{desc} = { len => $len, flags => $flags,
                           frag_total => int(($len + 3) / 4) };
        }
    }
    elsif (!exists $e->{frags}{$frag_idx}) {
        $e->{frags}{$frag_idx} = $body;
    }

    return $self->_try_emit($packet_id);
}

sub _try_emit {
    my ($self, $packet_id) = @_;
    my $e = $self->{pkts}{$packet_id};
    return () unless $e && defined $e->{desc};

    my $desc = $e->{desc};
    for my $k (1 .. $desc->{frag_total}) {
        return () unless exists $e->{frags}{$k};
    }
    my $raw = join '', map { $e->{frags}{$_} } 1 .. $desc->{frag_total};
    my $payload = substr($raw, 0, $desc->{len});
    delete $self->{pkts}{$packet_id};

    my $text = eval { my $c = $payload; utf8::decode($c) or die; $c } // $payload;
    return {
        event     => 'message',
        packet_id => $packet_id,
        ts_us     => $e->{ts},
        src       => $e->{src},
        dst       => $e->{dst},
        text      => $text,
        flags     => $desc->{flags},
    };
}

sub finalize {
    my ($self) = @_;
    my @events = map { { event => 'lost', packet_id => $_ } }
                 sort { $a <=> $b } keys %{ $self->{pkts} };
    %{ $self->{pkts} } = ();
    return @events;
}

# Self-certify on load: a multi-fragment round trip through the wire codec.
{
    my $msg = "DCF-Text over DeModFrame frames";
    my @frames = packetize($msg, 7, 123456, 0x00A1, 42);
    my $r = __PACKAGE__->new(accept_dst => 42);
    my @events;
    for my $f (@frames) {
        die "text frame must be a 17-byte DeModFrame\n"
            unless length($f) == 17 && ord(substr($f, 0, 1)) == 0xD3;
        push @events, $r->handle_frame($f);
    }
    my ($m) = grep { $_->{event} eq 'message' } @events;
    die "DCF::Text self-cert failed: message did not reassemble\n" unless $m;
    die "DCF::Text self-cert failed: payload mismatch\n"
        unless $m->{text} eq $msg && $m->{src} == 0x00A1 && $m->{dst} == 42;
}

1;
