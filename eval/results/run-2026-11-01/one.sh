#!/bin/bash
SP=/tmp/claude-0/-home-user-didactic-octo-adventure/60a1f488-5a7c-5512-a65c-2bcbfe6a52e2/scratchpad
id="$1"; q=$(python3 -c "import json,sys;print(next(x['question'] for x in json.load(open('/home/user/didactic-octo-adventure/eval/questions.json')) if x['id']==sys.argv[1]))" "$id")
cd $SP/runb_cwd
for try in 1 2 3; do
  claude -p "$(cat $SP/instr.txt)$q" --model claude-opus-5-5 --tools "" --mcp-config $SP/gita-mcp.json --strict-mcp-config --allowedTools "mcp__gita__*" --setting-sources "" --output-format stream-json --verbose --no-session-persistence > $SP/runb/$id.jsonl 2>$SP/runb/$id.err
  grep -q '"type":"result"' $SP/runb/$id.jsonl && grep -q '"subtype":"success"' $SP/runb/$id.jsonl && break
done
echo "$id done"
