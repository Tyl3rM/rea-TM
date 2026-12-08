"""Parse an existing app log offline; no adapter or vehicle access."""
from pathlib import Path
from collections import Counter
import hashlib,json,argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source',type=Path)
parser.add_argument('output',type=Path)
args=parser.parse_args()
source=args.source;raw=source.read_bytes();records=[];counts=Counter();prefixes=Counter()
for number,line in enumerate(raw.decode('ascii').splitlines(),1):
 b=bytes.fromhex(line)
 if b[:2]!=b'\x55\xaa':
  records.append({'line':number,'kind':'unframed','bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()});counts['unframed']+=1;continue
 if len(b)<8:
  records.append({'line':number,'kind':'truncated','bytes':len(b)});counts['truncated']+=1;continue
 n=int.from_bytes(b[4:6],'big');checksum=0
 for value in b[2:-1]:checksum^=value
 valid_length=len(b)==n+7;valid_checksum=checksum==b[-1]
 payload=b[7:-1]
 record={'line':number,'kind':'connector-frame','addresses_hex':b[2:4].hex().upper(),'counter':b[6],'declared_body_length':n,'bytes':len(b),'length_valid':valid_length,'xor_valid':valid_checksum,'payload_hex':payload.hex(' ').upper()}
 records.append(record);counts['frames']+=1;counts['length_valid']+=valid_length;counts['xor_valid']+=valid_checksum
 if valid_length and valid_checksum:prefixes[(record['addresses_hex'],payload[:2].hex().upper())]+=1
out={'source_file':source.name,'source_sha256':hashlib.sha256(raw).hexdigest(),'counts':dict(counts),'prefix_counts':[{'addresses_hex':a,'payload_prefix_hex':b,'count':v} for (a,b),v in sorted(prefixes.items())],'records':records,'limits':['App-written log, not an independent Bluetooth/CAN wire capture.','Prefix names require static-code correlation; unclassified prefixes stay unknown.','No assumption that each connector payload is an ECU request.','A byte counter can wrap or repeat; response matching is not inferred from counter alone.','Log copied while session open: this is a bounded snapshot, not a complete session.']}
args.output.write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:out[k] for k in ['counts','prefix_counts']},indent=2))
