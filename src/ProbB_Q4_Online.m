function ProbB_Q4_Online(teamId, baseUrl, cfg)
% 2026 CUMCM B 问题四 在线对战：全向+定向混合源
% 策略层与 ProbB_Q4_Local.m 逐函数一致；通信层严格按附件2
% 用法（队号不写死在代码里：运行时手动输入，或作为第一个参数传入）：
%       ProbB_Q4_Online
%       ProbB_Q4_Online('2026XXXXXXXX','http://127.0.0.1:2026')
% 三条铁律：(1) 接口只在测试窗口开放；(2) 报文体必须是 JSON 对象（webwrite+struct 只编码一次）；
%           (3) 新动作新 request_id，仅传输失败重试复用原 id。
if nargin < 1 || isempty(teamId)
    teamId = input('请输入队号：', 's');   % 运行时手动输入，不再硬编码
    teamId = strtrim(char(teamId));
end
if isnumeric(teamId), teamId = num2str(teamId); end
teamId = strtrim(char(teamId));
if isempty(teamId)
    error('q4:input', '队号不能为空：请重新运行并在提示后输入队号，或以第一个参数传入。');
end
if nargin < 2 || isempty(baseUrl), baseUrl = 'http://127.0.0.1:2026'; end
if nargin < 3, cfg = struct(); end
PRM = q4cfg(cfg);
clc;
COV = coverSet(PRM); CS = coverCheck(COV, PRM);
fprintf('\n==== 问题四 在线对战（全向+定向混合源）====\n');
fprintf('  队号 %s\n  地址 %s\n', teamId, baseUrl);
fprintf('  目标区 R0=%.0f m；ρ∈[%.0f,%.0f] m；定向源覆盖角 = 定向方向±90°(含)\n', PRM.R0, PRM.RHO_MIN, PRM.RHO_MAX);
fprintf('  认证阈值 %.2f m；清除半径 %.0f m；示向误差 ±%.2f°；κ=%.5f；步数上限 %d\n', PRM.Rclr, PRM.CLEAR_R, PRM.eps, contractionFactor(PRM.eps), PRM.maxHalve);
fprintf('  覆盖集 V：%d 点（七站 + 内环 %d 点 r=%.0f + 外环 %d 点 r=%.0f）\n', size(COV.P,1), PRM.innerN, PRM.innerR, PRM.outerN, PRM.outerR);
fprintf('  覆盖核验：采样 %d 点，最大方位隙角 %.1f°（需 <180°），不合格采样点 %d 个\n', CS.n, CS.maxGap, CS.nFail);
fprintf('  ★ 请先在模拟器里点“问题4演练测试”→确认开始→等 5 秒倒计时结束。\n');
CL = netNew(teamId, baseUrl, PRM);
CL = netWait(CL);
CL = netEnter(CL);
S = stNew(CL, PRM, COV, CS);
t0 = tic; S = st_run(S); el = toc(t0);
CL = S.CL;
if ~CL.exited && ~CL.uncertain
    try
        CL = netExit(CL);
    catch ME
        fprintf(2, '  /exit 失败：%s\n', ME.message);
    end
elseif CL.uncertain
    fprintf(2, '  ⚠ 存在结果不确定的请求：按附件2 §5.3 不再发送新动作（含 /exit）。请在模拟器界面手工中止。\n');
end
S.CL = CL; chk = S.chk; [nd, nu] = typeStat(S);
fprintf(['\n本局结果：清除 %d 个；平均定位清除时间 %.1f s/个；程序运行时间 %.1f s（虚拟用时 %.1f s）\n'], ...
        chk.cleared, CL.vt/max(chk.cleared,1), el, CL.vt);
fprintf(['  辅助统计：发现 %d，排除 %d，覆盖点 %d/%d | 行走 %.0f m，检测 %d 次，换频 %d 次，认证清除 %d，' ...
         '减半 %d，越界收紧 %d，重起链 %d，横向回退 %d\n'], ...
        chk.found, sum(~cellfun(@isempty,S.EXCL)), sum(S.Vdone), numel(S.Vdone), CL.moved, CL.nMeas, CL.nSw, ...
        S.cert, S.halve, S.backOver, S.relaunch, S.nBack);
fprintf('  类型判定（认证）：认证为定向 %d 个，无定向证据 %d 个\n', nd, nu);
fprintf('  接口请求 %d 次（重试 %d 次），剩余现实时间约 %.0f s\n', CL.requests, CL.retries, max(0, CL.remainingReal - toc(CL.tEnter)));
if ~isempty(S.err), fprintf(2, '  ⚠ 策略中止：%s\n', S.err); end
if chk.complete
    fprintf('  ★ 完成性核验通过（%s）\n', chk.reason);
else
    fprintf(2, '  ⚠ 完成性核验未通过（%s）：未完成频道 %d 个\n', chk.reason, chk.missing);
end
fprintf('  ⚠ 请记录模拟器“指令与反馈”里的【测试案例编码】用于表1填写。\n');
netDump(CL);
if ~isempty(PRM.plotGames) && ismember(1, PRM.plotGames)
    try
        plotQ4Online(S, PRM, 1);
    catch ME
        fprintf(2, '  ⚠ 绘图失败（不影响结果与日志）：%s\n', ME.message);
    end
end
end

function PRM = q4cfg(cfg)
H = 600*sqrt(3);
def = struct('R0',1800,'RHO_MIN',1000,'RHO_MAX',1500,'CLEAR_R',20,'NEAR_R',5, ...
    'eps',1.01,'sides',64,'pad',0.01,'Rclr',19.95,'fwd',750,'side',400,'maxHalve',20, ...
    'oppR',1200,'MIN_SRC',10,'MAX_SRC',16,'innerR',900,'innerN',12,'outerR',1900,'outerN',12, ...
    'gridStep',30,'fineStep',10,'rFine',1700,'maxBack',3,'backStep',[100 200 300], ...
    'maxTry',4,'maxRelaunch',2, ...
    'STA',[0 0; 1200 0; 600 H; -600 H; -1200 0; -600 -H; 600 -H], ...
    'plotGames',1,'saveFig',true,'figDir','figs', ...
    'logDir','runs_q3','waitS',300,'netRetries',3,'backoff',0.5,'timeout',10, ...
    'reserveReal',15,'reserveVirt',1.0,'verbose',true);
f = fieldnames(def);
for i = 1:numel(f)
    if ~isfield(cfg,f{i}) || isempty(cfg.(f{i})), cfg.(f{i}) = def.(f{i}); end
end
PRM = cfg;
end

function k = contractionFactor(epsdeg), k = sqrt(1.25 - cosd(epsdeg)); end

function COV = coverSet(PRM)
P = PRM.STA; nm = cell(1,7);
for i = 1:7, nm{i} = sprintf('S%d', i-1); end
for k = 0:PRM.innerN-1
    a = k*360/PRM.innerN; P(end+1,:) = PRM.innerR*[cosd(a) sind(a)]; nm{end+1} = sprintf('I%d', k+1);
end
for k = 0:PRM.outerN-1
    a = k*360/PRM.outerN; P(end+1,:) = PRM.outerR*[cosd(a) sind(a)]; nm{end+1} = sprintf('O%d', k+1);
end
COV = struct('P',P,'name',{nm},'n',size(P,1));
end

function CS = coverCheck(COV, PRM)
xs = -PRM.R0:PRM.gridStep:PRM.R0; [X,Y] = meshgrid(xs,xs);
sel = (X.^2 + Y.^2) <= PRM.R0^2; G = [X(sel) Y(sel)];
xf = -PRM.R0:PRM.fineStep:PRM.R0; [Xf,Yf] = meshgrid(xf,xf);
sel2 = (Xf.^2+Yf.^2) <= PRM.R0^2 & (Xf.^2+Yf.^2) >= PRM.rFine^2;
G = [G; Xf(sel2) Yf(sel2)];
V = COV.P; nFail = 0; maxGap = 0;
for i = 1:size(G,1)
    dx = V(:,1)' - G(i,1); dy = V(:,2)' - G(i,2);
    d = hypot(dx, dy); idx = find(d <= PRM.RHO_MIN);
    if numel(idx) < 2, nFail = nFail + 1; maxGap = 180; continue; end
    b = sort(mod(atan2d(dy(idx), dx(idx)) + 360, 360));
    mg = max([diff(b), 360 - b(end) + b(1)]);
    if mg > maxGap, maxGap = mg; end
    if mg > 180, nFail = nFail + 1; end
end
CS = struct('n', size(G,1), 'maxGap', maxGap, 'nFail', nFail);
end

function CL = netNew(teamId, baseUrl, PRM)
CL = struct();
CL.teamId = char(teamId); CL.baseUrl = regexprep(char(baseUrl), '/+$', ''); CL.PRM = PRM;
CL.tag = [datestr(now,'HHMMSS') num2str(randi(999))];
CL.seq = 0; CL.entered = false; CL.exited = false; CL.uncertain = false;
CL.virtualMax = []; CL.remainingReal = []; CL.tEnter = [];
CL.requests = 0; CL.retries = 0; CL.err = '';
CL.pos = [0 0]; CL.ch = 1; CL.vt = 0; CL.moved = 0;
CL.nMeas = 0; CL.nSw = 0; CL.nClrOK = 0; CL.nClrFail = 0;
CL.log = struct('x',0,'y',0,'t',0,'ev',0); CL.net = {};
end

function CL = netWait(CL)
t0 = tic; open = false; code = -1;
while toc(t0) < CL.PRM.waitS
    [code, err] = netProbe([CL.baseUrl '/enter'], CL.PRM.timeout);
    if any(code == [405 400 200]), open = true; break; end
    if CL.PRM.verbose
        if isempty(err), fprintf('  [%5.0f s] HTTP %d，继续等接口开放…\n', toc(t0), code);
        else, fprintf('  [%5.0f s] 接口未开放（%s）\n', toc(t0), shorten(err,60)); end
    end
    pause(2);
end
if ~open
    error('q4:net', ['等待 %d s 接口仍未开放。请先在模拟器里开始一局测试' ...
        '（“问题4演练测试”→确认→等 5 秒倒计时结束），再重跑本程序。'], CL.PRM.waitS);
end
fprintf('  ★ 接口已开放（GET /enter -> %d）。\n', code);
end

function [code, err] = netProbe(url, t)
code = -1; err = '';
try
    req = matlab.net.http.RequestMessage('get', matlab.net.http.HeaderField.empty(0,1));
    rsp = req.send(matlab.net.URI(url), mkOpt(t));
    code = double(rsp.StatusCode);
catch ME
    err = ME.message;
end
end

function CL = netEnter(CL)
[CL, r] = netSend(CL, '/enter', struct(), 0);
CL.entered = true; CL.tEnter = tic;
CL.remainingReal = gdef(r,'remaining_real_duration_s', 1200);
CL.virtualMax = gdef(r,'max_virtual_duration_s', 360000);
CL.vt = gdef(r,'virtual_time_s', 0);
CL.pos = [0 0]; CL.ch = 1;
CL = clLogPush(CL, [0 0], 0);
fprintf('  [/enter] accepted=true  remaining_real=%.0f s  max_virtual=%.0f s\n', CL.remainingReal, CL.virtualMax);
end

function CL = netExit(CL)
[CL, r] = netSend(CL, '/exit', struct(), 0);
CL.exited = true;
CL = clLogPush(CL, CL.pos, 4);
fprintf('  [/exit] exit_reason=%s  虚拟用时 %.1f s  行走 %.0f m  检测 %d 次\n', ...
        gdef(r,'exit_reason',''), CL.vt, CL.moved, CL.nMeas);
end

function [CL, r] = netSend(CL, path, fields, costGuess)
if ~isempty(CL.err), r = struct(); return; end
if CL.uncertain, CL.err = '上一请求结果不确定，按规范禁止再发送新动作'; r = struct(); return; end
if CL.exited, CL.err = '已 /exit，不再发送动作'; r = struct(); return; end
if ~any(strcmp(path, {'/enter','/exit'}))
    if ~isempty(CL.virtualMax) && CL.vt + costGuess >= CL.virtualMax - CL.PRM.reserveVirt
        CL.err = sprintf('虚拟时间预算不足（vt=%.1f + %.1f >= %.1f）', CL.vt, costGuess, CL.virtualMax);
        r = struct(); return;
    end
    if ~isempty(CL.tEnter) && toc(CL.tEnter) >= CL.remainingReal - CL.PRM.reserveReal
        CL.err = sprintf('现实时间预留已到（t=%.1f / remaining=%.0f s）', toc(CL.tEnter), CL.remainingReal);
        r = struct(); return;
    end
end
CL.seq = CL.seq + 1;
rid = sprintf('%s-%d', CL.tag, CL.seq);
payload = struct('arena_id','default','robot_id',CL.teamId,'request_id',rid);
fn = fieldnames(fields);
for i = 1:numel(fn), payload.(fn{i}) = fields.(fn{i}); end
r = struct();
for attempt = 1:CL.PRM.netRetries
    CL.requests = CL.requests + 1;
    CL = netLog(CL, struct('kind','request','path',path,'request_id',rid,'attempt',attempt,'payload',payload));
    [code, body, ok, trErr, r] = netPost(CL, path, payload);
    if trErr
        CL.retries = CL.retries + 1;
        CL = netLog(CL, struct('kind','transport_error','path',path,'request_id',rid,'attempt',attempt,'error',body));
        if attempt < CL.PRM.netRetries, pause(CL.PRM.backoff * attempt); continue; end
        CL.uncertain = true;
        CL.err = sprintf('传输层连续 %d 次失败：%s', CL.PRM.netRetries, shorten(body,120));
        r = struct(); return;
    end
    CL = netLog(CL, struct('kind','response','path',path,'request_id',rid,'attempt',attempt,'http_status',code,'body',body));
    if ok
        v = gdef(r,'virtual_time_s', CL.vt);
        if ~isempty(v) && ~isnan(v)
            if v + 1e-6 < CL.vt, CL.err = '被接受响应的虚拟时钟倒退'; r = struct(); return; end
            CL.vt = v;
        end
        return;
    end
    switch code
        case 200, CL.err = sprintf('%s 未执行：HTTP 200, accepted=false', path);
        case 409, CL.err = sprintf('同一 request_id 对应了不同动作（HTTP 409）：%s', rid);
        case {413, 415}, CL.err = sprintf('HTTP %d：请求体过大或 Content-Type 不受支持', code);
        case {429, 500}
            if attempt < CL.PRM.netRetries, pause(CL.PRM.backoff * attempt); continue; end
            CL.err = sprintf('HTTP %d 重试耗尽：%s', code, shorten(body,120));
        otherwise, CL.err = sprintf('%s 未执行：HTTP %d，%s', path, code, shorten(body,120));
    end
    r = struct(); return;
end
end

function [code, body, ok, trErr, resp] = netPost(CL, path, payload)
code = -1; body = ''; ok = false; trErr = false; resp = struct();
try
    opt = weboptions('MediaType','application/json','Timeout',CL.PRM.timeout);
    resp = webwrite([CL.baseUrl path], payload, opt);
    code = 200;
    ok = isfield(resp,'accepted') && isequal(resp.accepted, true);
    body = safeJson(resp);
catch ME
    [code, body] = netErrInfo(ME);
    if code < 0, trErr = true; body = ME.message; end
end
end

function [code, body] = netErrInfo(ME)
code = -1; body = '';
try
    if isa(ME,'matlab.net.http.HTTPException') && ~isempty(ME.Response)
        code = double(ME.Response.StatusCode);
        d = ME.Response.Body.Data;
        if isstruct(d) || iscell(d), body = safeJson(d);
        elseif ~isempty(d), body = native2unicode(uint8(d(:)'),'UTF-8'); end
    end
catch
end
if code < 0
    tk = regexp(ME.message, '状态\s*(\d+)', 'tokens', 'once');
    if ~isempty(tk), code = str2double(tk{1}); end
end
end

function [CL, res, brg] = netMeasure(CL, p, ch)
res = ''; brg = 0;
if ~isempty(CL.err), return; end
cost = norm(p - CL.pos)/5 + 5 + (ch ~= CL.ch);
[CL, r] = netSend(CL, '/measure', struct('position', struct('x',p(1),'y',p(2)), 'channel', ch), cost);
if ~isempty(CL.err), return; end
res = gdef(r,'measure_result','');
if ~any(strcmp(res, {'direction','near','no_signal'})), CL.err = sprintf('未知 measure_result：%s', res); return; end
if strcmp(res,'direction')
    brg = gdef(r,'svd_deg', NaN);
    if ~(brg >= 0 && brg < 360), CL.err = 'svd_deg 不在 [0,360)'; return; end
end
CL.moved = CL.moved + norm(p - CL.pos);
if ch ~= CL.ch, CL.nSw = CL.nSw + 1; end
CL.pos = p; CL.ch = ch; CL.nMeas = CL.nMeas + 1;
CL = clLogPush(CL, p, 1);
if CL.PRM.verbose
    if strcmp(res,'direction')
        fprintf('  [%7.1f s] /measure (%7.1f,%7.1f) ch%2d -> direction %6.2f°\n', CL.vt, p(1), p(2), ch, brg);
    else
        fprintf('  [%7.1f s] /measure (%7.1f,%7.1f) ch%2d -> %s\n', CL.vt, p(1), p(2), ch, res);
    end
end
end

function [CL, ok] = netClear(CL, p, ch)
ok = false;
if ~isempty(CL.err), return; end
cost = norm(p - CL.pos)/5 + 5;
[CL, r] = netSend(CL, '/clear', struct('position', struct('x',p(1),'y',p(2)), 'channel', ch), cost);
if ~isempty(CL.err), return; end
rs = gdef(r,'clear_result','');
if ~any(strcmp(rs, {'success','no_target_in_range'})), CL.err = sprintf('未知 clear_result：%s', rs); return; end
ok = strcmp(rs,'success');
CL.moved = CL.moved + norm(p - CL.pos);
CL.pos = p;
if ok, CL.nClrOK = CL.nClrOK + 1; else, CL.nClrFail = CL.nClrFail + 1; end
CL = clLogPush(CL, p, 2 + ~ok);
if CL.PRM.verbose, fprintf('  [%7.1f s] /clear  (%7.1f,%7.1f) ch%2d -> %s\n', CL.vt, p(1), p(2), ch, rs); end
end

function CL = netLog(CL, ev), CL.net{end+1} = ev; end

function netDump(CL)
if ~exist(CL.PRM.logDir,'dir'), mkdir(CL.PRM.logDir); end
fp = fullfile(CL.PRM.logDir, sprintf('q4_online_%s.jsonl', CL.tag));
lines = cell(1, numel(CL.net));
for i = 1:numel(CL.net)
    try, lines{i} = jsonencode(CL.net{i}); catch, lines{i} = '{}'; end
end
fid = fopen(fp,'wb');
if fid > 0
    fwrite(fid, uint8(unicode2native(strjoin(lines, sprintf('\n')),'UTF-8')), 'uint8');
    fclose(fid);
    fprintf('  指令日志：%s\n', fp);
end
end

function CL = clLogPush(CL, p, ev)
CL.log.x(end+1,1)=p(1); CL.log.y(end+1,1)=p(2);
CL.log.t(end+1,1)=CL.vt; CL.log.ev(end+1,1)=ev;
end

function P = outerPoly(c, r, sides)
vr = r/cos(pi/sides); a = ((1:sides)'-0.5)*2*pi/sides; P = c + vr*[cos(a) sin(a)];
end

function Q = clipHP(P, n, lim)
if size(P,1) < 1, Q = zeros(0,2); return; end
Q = zeros(size(P,1)+2,2); q = 0; m = size(P,1); prev = P(m,:);
gp = n(1)*prev(1) + n(2)*prev(2) - lim;
for i = 1:m
    cur = P(i,:); gc = n(1)*cur(1) + n(2)*cur(2) - lim;
    if (gp <= 0) ~= (gc <= 0)
        den = gp - gc;
        if den ~= 0, q=q+1; Q(q,:) = prev + (gp/den)*(cur-prev); end
    end
    if gc <= 0, q=q+1; Q(q,:) = cur; end
    prev = cur; gp = gc;
end
Q = Q(1:q,:);
if size(Q,1) > 1
    keep = [true; sqrt(sum(diff(Q).^2,2)) > 1e-9]; Q = Q(keep,:);
    if size(Q,1) > 1 && norm(Q(1,:)-Q(end,:)) < 1e-9, Q(end,:) = []; end
end
end

function P = cutSector(P, p, brg, epsdeg, pad)
lo=(brg-epsdeg)*pi/180; hi=(brg+epsdeg)*pi/180;
ul=[cos(lo) sin(lo)]; uu=[cos(hi) sin(hi)];
P = clipHP(P, [ul(2) -ul(1)], ul(2)*p(1)-ul(1)*p(2)+pad);
if size(P,1) >= 3, P = clipHP(P, [-uu(2) uu(1)], -uu(2)*p(1)+uu(1)*p(2)+pad); end
end

function P = localizeQ4(obs, epsdeg, sides, pad, R0, RHO_MAX)
P = outerPoly([0 0], R0+pad, sides);
nrm = [cos((0:sides-1)'*2*pi/sides), sin((0:sides-1)'*2*pi/sides)];
for i = 1:size(obs,1)
    p = obs(i,1:2);
    P = cutSector(P, p, obs(i,3), epsdeg, pad);
    if size(P,1) < 3, P = zeros(0,2); return; end
    for k = 1:sides
        nn = nrm(k,:);
        P = clipHP(P, nn, nn(1)*p(1)+nn(2)*p(2) + RHO_MAX + pad);
    end
    if size(P,1) < 3, P = zeros(0,2); return; end
end
end

function C = mecCircle(P, pad)
n = size(P,1); c = P(1,:); r = 0;
for i = 2:n
    p = P(i,:);
    if norm(p-c) <= r, continue; end
    c = p; r = 0;
    for j = 1:i-1
        q = P(j,:);
        if norm(q-c) <= r, continue; end
        if r == 0, c = (p+q)/2; r = norm(p-c);
        else, [c, r] = twoBoundary(P(1:j,:), p, q); end
    end
end
r = max(sqrt(sum((P-c).^2,2))) + pad; C = [c r];
end

function [c, r] = twoBoundary(pts, p, q)
[c, r] = diamCircle(p, q);
pq = q-p; bL=[]; bR=[]; sL=[]; sR=[]; rL=inf; rR=inf;
for i = 1:size(pts,1)
    x = pts(i,:);
    if norm(x-c) <= r, continue; end
    [cc, rr] = circum2(p, q, x); if isnan(rr), continue; end
    sc = pq(1)*(cc(2)-p(2)) - pq(2)*(cc(1)-p(1));
    sd = pq(1)*(x(2)-p(2)) - pq(2)*(x(1)-p(1));
    if sd > 0 && (isempty(sL) || sc > sL), bL=cc; rL=rr; sL=sc;
    elseif sd < 0 && (isempty(sR) || sc < sR), bR=cc; rR=rr; sR=sc; end
end
if isempty(bL) && isempty(bR), return; end
if isempty(bL), c=bR; r=rR; return; end
if isempty(bR), c=bL; r=rL; return; end
if rL <= rR, c=bL; r=rL; else, c=bR; r=rR; end
end

function [c, r] = diamCircle(p, q), c = (p+q)/2; r = norm(p-c); end

function [cen, rad] = circum2(a, b, cc)
u=b-a; v=cc-a; det2 = 2*(u(1)*v(2)-u(2)*v(1));
if abs(det2) <= 1e-13*max(1, norm(u)*norm(v)), cen=[NaN NaN]; rad=NaN; return; end
u2=u*u'; v2=v*v';
cen = a + [(v(2)*u2-u(2)*v2)/det2, (u(1)*v2-v(1)*u2)/det2];
rad = max([norm(cen-a) norm(cen-b) norm(cen-cc)]);
end

function [tgt, nb] = halfStep(pos, brg, bound, epsdeg, pad)
tgt = pos + (bound/2)*[cosd(brg) sind(brg)]; nb = contractionFactor(epsdeg)*bound + pad;
end

function [a, b] = secondPtCand(obs1, fwd, side)
u=[cosd(obs1(3)) sind(obs1(3))]; v=[-u(2) u(1)];
cen = obs1(1:2) + fwd*u; a = cen + side*v; b = cen - side*v;
end

function [anc, bnd] = refineAnchor(P, cc, cr, cur, epsdeg, pad, Rclr, RHO_MIN)
bnd = max(sqrt(sum((P-cc).^2,2))) + pad; anc = cc;
if size(P,1) < 2 || cr < 35, return; end
dm=0; L=P(1,:); R=P(1,:);
for i = 1:size(P,1)
    for j = i+1:size(P,1)
        dd = norm(P(i,:)-P(j,:));
        if dd > dm, dm=dd; L=P(i,:); R=P(j,:); end
    end
end
if dm < 1e-5, return; end
along = (R-L)/dm; acr = [-along(2) along(1)];
w = max(P*acr') - min(P*acr');
if dm < 3*max(w,1e-5), return; end
hyp = L + ((0.05:0.15:0.95)')*(R-L);
cand = cc;
for off = [20 40 80], cand(end+1,:)=cc+off*acr; cand(end+1,:)=cc-off*acr; end
tw = 1; if (cur-cc)*along' < 0, tw = -1; end
ec = cc + tw*cr*0.5*along;
for off = [20 40 80], cand(end+1,:)=ec+off*acr; cand(end+1,:)=ec-off*acr; end
bl = [inf inf inf inf];
for i = 1:size(cand,1)
    b = max(sqrt(sum((P-cand(i,:)).^2,2))) + pad;
    if b >= RHO_MIN-0.1, continue; end
    out = zeros(0,1);
    for h = 1:size(hyp,1)
        for e = [-0.99 0 0.99]
            out(end+1,1) = predTravel(P, cand(i,:), b, hyp(h,:), e, cur, epsdeg, pad, Rclr);
        end
    end
    key = [0.8*mean(out)+0.2*max(out), norm(cur-cand(i,:)), cand(i,1), cand(i,2)];
    if lexless(key, bl), bl=key; anc=cand(i,:); bnd=b; end
end
end

function T = predTravel(P, anchor, bound, hyp, err, cur, epsdeg, pad, Rclr)
T = norm(cur-anchor);
for st = 1:12
    T = T + 25;
    dl = hyp - anchor;
    if norm(dl) <= 5, T = T + 25; return; end
    brg = mod(atan2d(dl(2),dl(1)) + err, 360);
    P = cutSector(P, anchor, brg, epsdeg, pad);
    if size(P,1) < 3, T = T + 2*bound + 100; return; end
    C = mecCircle(P, pad);
    if norm(anchor-C(1:2)) + C(3) <= Rclr, T = T + 25; return; end
    if C(3) <= Rclr, T = T + norm(anchor-C(1:2)) + 25; return; end
    [tgt, nb] = halfStep(anchor, brg, bound, epsdeg, pad);
    T = T + norm(anchor-tgt);
    if nb <= Rclr, T = T + 25; return; end
    anchor = tgt; bound = nb;
end
T = T + 2*bound + 100;
end

function q = adaptiveSecondPoint(obs, cur, PRM)
[P, C] = localizeQ4(obs, PRM.eps, PRM.sides, PRM.pad, PRM.R0, PRM.RHO_MAX);
first = obs(1,:); u = [cosd(first(3)) sind(first(3))];
rlim = PRM.RHO_MIN - 0.1; minBase = 20;
old = secondPtCand(first, PRM.fwd, PRM.side); oldc = [old(1,:); old(2,:)];
safe = false(size(oldc,1),1);
for i = 1:size(oldc,1)
    safe(i) = all(sqrt(sum((obs(:,1:2)-oldc(i,:)).^2,2)) >= minBase) && (max(sqrt(sum((P-oldc(i,:)).^2,2))) <= rlim);
end
fallback = oldc(safe,:);
cand = cur; cand(end+1,:) = C(1:2); cc = C(1:2); cr = C(3);
sr = rlim - cr - PRM.pad;
if sr > 0
    off = cur-cc; dd = norm(off);
    if dd > 0, cand(end+1,:) = cc + off*min(1, sr/dd); end
    for i = 0:23, cand(end+1,:) = cc + sr*[cosd(i*15) sind(i*15)]; end
    angs = [0:15:345, atan2d(off(2),off(1))];
    for a = angs
        ray = [cosd(a) sind(a)]; al = rlim*2;
        for i = 1:size(P,1)
            rel = cc - P(i,:); pr = rel*ray';
            disc = pr^2 + rlim^2 - rel*rel';
            if disc < 0, al = 0; break; end
            al = min(al, -pr + sqrt(disc));
        end
        al = max(0, al-PRM.pad);
        cand(end+1,:) = cc + al*ray; cand(end+1,:) = cc + (al/2)*ray;
    end
end
pn = min(P*u',[],1); pf = max(P*u',[],1);
nv = P(find(P*u' == pn,1),:); fv = P(find(P*u' == pf,1),:);
hyp = [cc; cc+0.55*(nv-cc); cc+0.55*(fv-cc)];
er = PRM.eps*pi/180; sn = sin(er); csn = cos(er);
best = inf; q = [];
for i = 1:size(cand,1)
    x = cand(i,:);
    if ~all(isfinite(x)) || ~all(sqrt(sum((obs(:,1:2)-x).^2,2)) >= minBase), continue; end
    if max(sqrt(sum((P-x).^2,2))) > rlim, continue; end
    rr = zeros(1,size(hyp,1));
    for h = 1:size(hyp,1)
        r1 = hyp(h,:)-first(1:2); r2 = hyp(h,:)-x;
        d1 = norm(r1); d2 = norm(r2);
        if d2 <= 5, rr(h) = 0; continue; end
        den = d1*d2; csint = 0;
        if den > 1e-9, csint = abs(r1(1)*r2(2)-r1(2)*r2(1))/den; end
        rr(h) = min(cr, sn*(d1+d2)/max(csint,0.02));
    end
    shape = 1.2*mean(rr)+0.3*max(rr);
    rel = x-first(1:2);
    tr = abs(u(1)*rel(2)-u(2)*rel(1)); lo = abs(u*rel');
    base = 1.2*max(0, 120-max(0, tr*csn-lo*sn));
    tot = norm(cur-x) + norm(x-cc) + shape + base;
    if tot < best, best = tot; q = x; end
end
if isempty(q)
    if ~isempty(fallback)
        dd = sqrt(sum((fallback-cur).^2,2)); [~,k] = min(dd); q = fallback(k,:);
    else
        error('q4:geo','没有通过接收范围与基线检查的第二检测点');
    end
end
end

function q = chooseClearPoint(P, cc, cur, fb, fol, R)
q = fb;
if size(P,1) < 3, return; end
if max(sqrt(sum((P-fb).^2,2))) > R, return; end
if max(sqrt(sum((P-cur).^2,2))) <= R, q = cur; return; end
rad = R-1e-4; cand = fb; cand(end+1,:) = cc;
if ~isempty(fol)
    cand(end+1,:) = fol;
    disp = fol-cur; Lg = norm(disp);
    if Lg > 1e-9
        ray = disp/Lg; lo = 0; hi = Lg; ok = true;
        for i = 1:size(P,1)
            rel = cur-P(i,:); pr = rel*ray';
            disc = pr^2+rad^2-rel*rel';
            if disc < 0, ok = false; break; end
            rt = sqrt(disc); lo = max(lo,-pr-rt); hi = min(hi,-pr+rt);
        end
        if ok && lo <= hi
            x = cur + ((lo+min(hi,lo+1e-4))/2)*ray;
            if max(sqrt(sum((P-x).^2,2))) <= R, q = x; return; end
        end
    end
end
for i = 1:size(P,1)
    for d = [1 2]
        if d == 1, dd = cur; else, dd = fol; end
        if isempty(dd), continue; end
        off = dd-P(i,:); l = norm(off);
        if l > 1e-9, cand(end+1,:) = P(i,:)+off*(rad/l); end
    end
end
for i = 1:size(P,1)-1
    for j = i+1:size(P,1)
        off = P(j,:)-P(i,:); sep = norm(off);
        if sep <= 1e-9 || sep > 2*rad, continue; end
        mid = (P(i,:)+P(j,:))/2; acr = [-off(2) off(1)]/sep;
        hw = sqrt(max(0, rad^2-sep^2/4));
        cand(end+1,:) = mid+hw*acr; cand(end+1,:) = mid-hw*acr;
    end
end
angs = [0:15:345, atan2d(cur(2)-cc(2), cur(1)-cc(1))];
if ~isempty(fol), angs(end+1) = atan2d(fol(2)-cc(2), fol(1)-cc(1)); end
for a = angs
    ray = [cosd(a) sind(a)]; al = 2*rad;
    for i = 1:size(P,1)
        rel = cc-P(i,:); pr = rel*ray';
        disc = pr^2+rad^2-rel*rel';
        if disc < 0, al = -1; break; end
        al = min(al, -pr+sqrt(disc));
    end
    if al > 0, cand(end+1,:) = cc + max(0, al-1e-5)*ray; end
end
bl = [inf inf inf inf];
for i = 1:size(cand,1)
    x = cand(i,:);
    if max(sqrt(sum((P-x).^2,2))) > R, continue; end
    in = norm(cur-x); out = 0;
    if ~isempty(fol), out = norm(x-fol); end
    key = [in+out, in, x(1), x(2)];
    if lexless(key, bl), bl = key; q = x; end
end
end

function tf = lexless(a, b)
tf = false;
for i = 1:numel(a)
    if a(i) < b(i), tf = true; return; end
    if a(i) > b(i), return; end
end
end

function ord = openRoute(start, names, pts)
n = size(pts,1);
if n == 0, ord = {}; return; end
if n == 1, ord = names; return; end
node = [pts; start; start]; D = zeros(n+2);
for i = 1:n+2
    for j = 1:n+2
        if i > n && j > n, continue; end
        if i == n+2 || j == n+2, D(i,j) = 0; else, D(i,j) = norm(node(i,:)-node(j,:)); end
    end
end
if n <= 11, idx = exactRoute(D, n); else, idx = heuristicRoute(D, n, 4, 25); end
ord = names(idx);
end

function route = exactRoute(D, n)
M = 2^n; full = M-1; C = inf(M,n); PAR = zeros(M,n);
for j = 1:n, C(2^(j-1), j) = D(n+1, j); end
for mask = 1:full
    for last = 1:n
        if bitand(mask, 2^(last-1)) == 0, continue; end
        cur = C(mask,last); if ~isfinite(cur), continue; end
        rem = bitxor(full, mask);
        for nxt = 1:n
            if bitand(rem, 2^(nxt-1)) == 0, continue; end
            nm = mask + 2^(nxt-1); cand = cur + D(last,nxt);
            if cand < C(nm,nxt)-1e-9, C(nm,nxt)=cand; PAR(nm,nxt)=last; end
        end
    end
end
bc = inf; last = 1;
for j = 1:n
    c = C(full,j) + D(j,n+2);
    if c < bc-1e-9, bc = c; last = j; end
end
route = zeros(1,n); mask = full; k = n; cur = last;
while cur > 0 && k >= 1
    route(k) = cur; p = PAR(mask,cur); mask = mask - 2^(cur-1); cur = p; k = k-1;
end
end

function route = heuristicRoute(D, n, nStarts, nRounds)
S = n+1; E = n+2; bestR = []; bestC = inf;
[~, firsts] = sort(D(S,1:n)); firsts = firsts(1:min(nStarts, n));
for first = firsts
    rest = setdiff(1:n, first); route = first;
    while ~isempty(rest)
        [~, k] = min(D(route(end), rest)); route(end+1) = rest(k); rest(k) = [];
    end
    c0 = pathCost(D, route, S, E);
    if c0 < bestC-1e-9, bestR = route; bestC = c0; end
    r2 = improveRoute(route, D, n, nRounds); c2 = pathCost(D, r2, S, E);
    if c2 < bestC-1e-9, bestR = r2; bestC = c2; end
end
route = bestR;
end

function c = pathCost(D, route, S, E)
c = D(S, route(1));
for i = 1:numel(route)-1, c = c + D(route(i), route(i+1)); end
c = c + D(route(end), E);
end

function route = improveRoute(route, D, n, nRounds)
S = n+1; E = n+2;
for it = 1:nRounds
    bd = -1e-9; mv = 0; bi = 0; bj = 0;
    for L = 1:n-1
        before = S; if L > 1, before = route(L-1); end
        for R = L+1:n
            after = E; if R < n, after = route(R+1); end
            dl = D(before,route(R))+D(route(L),after)-D(before,route(L))-D(route(R),after);
            if dl < bd, bd = dl; mv = 1; bi = L; bj = R; end
        end
    end
    for sr = 1:n
        node = route(sr);
        before = S; if sr > 1, before = route(sr-1); end
        after = E; if sr < n, after = route(sr+1); end
        rem = D(before,after)-D(before,node)-D(node,after);
        red = route([1:sr-1, sr+1:n]);
        for dst = 1:n
            if dst == sr, continue; end
            b2 = S; if dst > 1, b2 = red(dst-1); end
            a2 = E; if dst <= n-1, a2 = red(dst); end
            dl = rem + D(b2,node)+D(node,a2)-D(b2,a2);
            if dl < bd, bd = dl; mv = 2; bi = sr; bj = dst; end
        end
    end
    if mv == 0, break; end
    if mv == 1
        route(bi:bj) = route(bj:-1:bi);
    else
        node = route(bi); red = route([1:bi-1, bi+1:n]);
        route = [red(1:bj-1), node, red(bj:end)];
    end
end
end

function S = stNew(CL, PRM, COV, CS)
S.CL = CL; S.PRM = PRM; S.COV = COV; S.CS = CS;
S.OBS = cell(1,20); S.NS = cell(1,20); S.EXCL = cell(1,20);
S.DISC = false(1,20); S.CLR = false(1,20); S.TYP = zeros(1,20);
S.VM = zeros(20, COV.n); S.Vdone = false(1, COV.n); S.tries = zeros(1,20);
S.CLRPOS = nan(20,2); S.CLRT = nan(20,1); S.THETA = nan(20,2);
S.follow = []; S.err = ''; S.halve = 0; S.cert = 0;
S.nBack = 0; S.backOver = 0; S.relaunch = 0; S.phase = 'enter';
for c = 1:20, S.OBS{c} = zeros(0,3); S.NS{c} = zeros(0,2); end
S.chk = struct('complete',false,'cleared',0,'found',0,'missing',0,'reason','not_started');
end

function S = stErr(S, msg), S.err = msg; end
function n = st_found(S), n = sum(S.DISC); end

function [nd, nu] = typeStat(S)
t = reshape(S.TYP, 1, []); c = reshape(S.CLR, 1, []);
nd = sum(t == 1); nu = sum(t == 0 & c);
end

function [S, res, brg] = st_measure(S, ch, pos, k)
res = ''; brg = 0;
if ~isempty(S.err), return; end
if S.CLR(ch) || ~isempty(S.EXCL{ch}), S = stErr(S, '不能继续检测已完成或已排除的频道'); return; end
[S.CL, res, brg] = netMeasure(S.CL, pos, ch);
if ~isempty(S.CL.err), S = stErr(S, S.CL.err); return; end
if ~isempty(k)
    if strcmp(res,'direction'), S.VM(ch,k) = 1;
    elseif strcmp(res,'near'), S.VM(ch,k) = 2;
    else, S.VM(ch,k) = 3; end
end
if strcmp(res,'direction') || strcmp(res,'near'), S.DISC(ch) = true; end
if strcmp(res,'no_signal') && ~any(sqrt(sum((S.NS{ch}-pos).^2,2)) < 1e-5), S.NS{ch}(end+1,:) = pos; end
if strcmp(res,'direction')
    if ~any(sqrt(sum((S.OBS{ch}(:,1:2)-pos).^2,2)) < 1e-5), S.OBS{ch}(end+1,:) = [pos brg]; end
end
if st_found(S) > S.PRM.MAX_SRC, S = stErr(S, '发现频道数超过题目上限 16'); end
end

function S = st_scanPoint(S, k)
order = [S.CL.ch, setdiff(1:20, S.CL.ch)];
for ch = order
    if ~isempty(S.err), return; end
    if S.CLR(ch) || ~isempty(S.EXCL{ch}) || size(S.OBS{ch},1) >= 2, continue; end
    if S.VM(ch,k) ~= 0, continue; end
    [S, res] = st_measure(S, ch, S.COV.P(k,:), k);
    if ~isempty(S.err), return; end
    if strcmp(res,'near'), S = st_clearNear(S, ch); end
    S = st_updateExclusions(S);
end
S.Vdone(k) = true;
end

function S = st_updateExclusions(S)
f = st_found(S);
for ch = 1:20
    if S.DISC(ch) || S.CLR(ch) || ~isempty(S.EXCL{ch}), continue; end
    if f == S.PRM.MAX_SRC, S.EXCL{ch} = '16_distinct_sources_already_discovered';
    elseif all(S.VM(ch,:) == 3), S.EXCL{ch} = 'all_cover_set_points_no_signal'; end
end
end

function [S, ok] = st_clear(S, ch, pos)
ok = false;
if ~isempty(S.err), return; end
if S.CLR(ch), S = stErr(S, '不重复清除已成功清除的频道'); return; end
if ~isempty(S.OBS{ch})
    try
        [P, C] = localizeQ4(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
        adj = chooseClearPoint(P, C(1:2), S.CL.pos, pos, S.follow, S.PRM.Rclr);
        if norm(adj-pos) > 1e-5, pos = adj; end
    catch
    end
end
[S.CL, ok] = netClear(S.CL, pos, ch);
if ~isempty(S.CL.err), S = stErr(S, S.CL.err); return; end
if ok
    S.DISC(ch)=true; S.CLR(ch)=true; S.EXCL{ch}='';
    S.CLRPOS(ch,:)=pos; S.CLRT(ch)=S.CL.vt; S.cert=S.cert+1;
    S = st_typeJudge(S, ch);
end
end

function S = st_clearNear(S, ch)
[S, ok] = st_clear(S, ch, S.CL.pos);
if ~ok && isempty(S.err), S = stErr(S, 'near 后原地清除仍失败，与题目规则矛盾'); end
end

function S = st_typeJudge(S, ch)
S.TYP(ch) = 0; S.THETA(ch,:) = [NaN NaN];
if isempty(S.NS{ch}) || isempty(S.OBS{ch}), return; end
try
    P = localizeQ4(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
catch
    return;
end
if size(P,1) < 3, return; end
rlim = S.PRM.RHO_MIN - 0.1; hit = false; bmn = inf; bmx = -inf;
for j = 1:size(S.NS{ch},1)
    q = S.NS{ch}(j,:);
    if max(sqrt(sum((P-q).^2,2))) > rlim, continue; end
    hit = true;
    b = mod(atan2d(P(:,2)-q(2), P(:,1)-q(1)) + 360, 360);
    bmn = min(bmn, min(b)); bmx = max(bmx, max(b));
end
if hit
    S.TYP(ch) = 1; S.THETA(ch,:) = [mod(bmx+90,360), mod(bmn+270,360)];
end
end

function [S, ok] = st_tryRefinedClear(S, ch)
ok = false;
if ~isempty(S.err), return; end
try
    [~, C] = localizeQ4(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
catch
    return;
end
c = C(1:2); r = C(3);
if norm(S.CL.pos-c)+r <= S.PRM.Rclr, tgt = S.CL.pos;
elseif r <= S.PRM.Rclr, tgt = c;
else, return; end
[S, ok] = st_clear(S, ch, tgt);
end

function S = st_halve(S, ch, pos, brg, bound)
% 减半逼近：no_signal ⇒ 上界收紧（(d-t)cosψ 决定前后半平面，故 d<t）；direction ⇒ κ 减半
for step = 0:S.PRM.maxHalve
    if ~isempty(S.err), return; end
    P = []; gb = bound;
    try
        P = localizeQ4(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
        gb = max(sqrt(sum((P-pos).^2,2))) + S.PRM.pad;
    catch
    end
    if gb < bound, bound = gb; end
    if bound <= S.PRM.Rclr
        [S, ok] = st_clear(S, ch, pos);
        if ok, return; end
        if ~isempty(S.err), return; end
        S.relaunch = S.relaunch + 1;
        if S.relaunch > S.PRM.maxRelaunch, S = stErr(S, sprintf('频道 %d 认证上界内清除连续失败', ch)); return; end
        S.nBack = S.nBack + 1;
        v = [-sind(brg) cosd(brg)];
        cand = pos + 300*v*(2*mod(S.relaunch,2) - 1);
        [S, res, brg2] = st_measure(S, ch, cand, []);
        if ~isempty(S.err), return; end
        if strcmp(res,'near'), S = st_clearNear(S, ch); return; end
        if ~strcmp(res,'direction'), S = stErr(S, '清除失败后无法重新取得正向观测'); return; end
        pos = cand; brg = brg2; bound = S.PRM.RHO_MAX;
        continue;
    end
    if step == S.PRM.maxHalve, S = stErr(S, '减半/收紧达到步数上限，目标仍未完成'); return; end
    t = bound/2; tgt = pos + t*[cosd(brg) sind(brg)];
    S.halve = S.halve + 1;
    [S, res, brg2] = st_measure(S, ch, tgt, []);
    if ~isempty(S.err), return; end
    if strcmp(res,'near'), S = st_clearNear(S, ch); return; end
    if strcmp(res,'direction')
        [S, ok] = st_tryRefinedClear(S, ch);
        if ok, return; end
        pos = tgt; brg = brg2; bound = contractionFactor(S.PRM.eps)*bound + S.PRM.pad;
        continue;
    end
    S.backOver = S.backOver + 1;
    S = st_typeJudge(S, ch);
    bound = min(bound, 1.05*t + S.PRM.pad);
end
end

function [S, res, brg] = st_backOff(S, ch, pos, brg)
res = ''; brg = 0;
S.nBack = S.nBack + 1;
u = [cosd(brg) sind(brg)]; v = [-u(2) u(1)];
dlt = S.PRM.backStep(min(S.nBack, numel(S.PRM.backStep)));
cand = [pos + dlt*v; pos - dlt*v];
best = inf; pick = cand(1,:);
for i = 1:2
    c = cand(i,:); t = norm(S.CL.pos - c);
    if t < best, best = t; pick = c; end
end
[S, res, brg] = st_measure(S, ch, pick, []);
end

function S = st_resolve(S, ch)
if S.CLR(ch), return; end
if size(S.OBS{ch},1) < 2, S = stErr(S, '本分支要求至少两处方向观测'); return; end
try
    [P, C] = localizeQ4(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
catch
    S = st_recover(S, ch); return;
end
cur = S.CL.pos; cc = C(1:2); cr = C(3);
if norm(cur-cc)+cr <= S.PRM.Rclr
    [S, ok] = st_clear(S, ch, cur);
    if ~ok && isempty(S.err), S = st_recover(S, ch); end
    return;
end
if cr <= S.PRM.Rclr
    [S, ok] = st_clear(S, ch, cc);
    if ~ok && isempty(S.err), S = st_recover(S, ch); end
    return;
end
if cr < S.PRM.RHO_MIN - S.PRM.pad
    [anc, bnd] = refineAnchor(P, cc, cr, cur, S.PRM.eps, S.PRM.pad, S.PRM.Rclr, S.PRM.RHO_MIN);
else
    o1 = S.OBS{ch}(1,:);
    anc = o1(1:2) + (S.PRM.RHO_MAX/2)*[cosd(o1(3)) sind(o1(3))];
    bnd = contractionFactor(S.PRM.eps)*S.PRM.RHO_MAX + S.PRM.pad;
end
[S, res, brg] = st_measure(S, ch, anc, []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    [S, ok] = st_tryRefinedClear(S, ch);
    if ~ok && isempty(S.err), S = st_halve(S, ch, anc, brg, bnd); end
else
    S = st_recover(S, ch);
end
end

function S = st_recover(S, ch)
o = S.OBS{ch};
if isempty(o), S = stErr(S, '缺少可信方向观测，无法启动保守恢复'); return; end
anchor = o(end,1:2);
[S, res, brg] = st_measure(S, ch, anchor, []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    S = st_halve(S, ch, anchor, brg, S.PRM.RHO_MAX);
else
    [S, res, brg] = st_backOff(S, ch, anchor, o(end,3));
    if ~isempty(S.err), return; end
    if strcmp(res,'direction'), S = st_halve(S, ch, S.CL.pos, brg, S.PRM.RHO_MAX); end
end
end

function S = st_resolveTarget(S, ch)
if ~isempty(S.err), return; end
S.tries(ch) = S.tries(ch) + 1;
if S.tries(ch) > S.PRM.maxTry, S = stErr(S, sprintf('频道 %d 连续 %d 次处理仍未清除', ch, S.PRM.maxTry)); return; end
if size(S.OBS{ch},1) == 1
    [S, ok] = st_tryRefinedClear(S, ch);
    if ok, return; end
end
if size(S.OBS{ch},1) >= 2, S = st_resolve(S, ch); return; end
if isempty(S.OBS{ch}), S = stErr(S, '目标缺少方向观测，不能安排补测'); return; end
try
    sec = adaptiveSecondPoint(S.OBS{ch}, S.CL.pos, S.PRM);
catch
    S = st_recover(S, ch); return;
end
[S, res] = st_measure(S, ch, sec, []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    S = st_resolve(S, ch);
else
    S = st_recover(S, ch);
end
end

function S = st_opportunistic(S)
cur = S.CL.pos;
for ch = [S.CL.ch, setdiff(1:20, S.CL.ch)]
    if ~isempty(S.err), return; end
    if S.CLR(ch) || isempty(S.OBS{ch}) || size(S.OBS{ch},1) >= 2, continue; end
    o = S.OBS{ch};
    if any(sqrt(sum((o(:,1:2)-cur).^2,2)) < 150), continue; end
    if any(sqrt(sum((S.NS{ch}-cur).^2,2)) <= 1e-5), continue; end
    try
        [~, C] = localizeQ4(o, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
    catch
        continue;
    end
    if norm(cur - C(1:2)) >= S.PRM.oppR, continue; end
    [S, res] = st_measure(S, ch, cur, []);
    if ~isempty(S.err), return; end
    if strcmp(res,'near'), S = st_clearNear(S, ch); end
    S = st_updateExclusions(S);
end
end

function chk = st_completion(S)
found = st_found(S); cleared = sum(S.CLR); miss = 0;
for ch = 1:20
    if S.CLR(ch), continue; end
    if ((found == S.PRM.MAX_SRC) && ~S.DISC(ch)) || (~S.DISC(ch) && all(S.VM(ch,:) == 3)), continue; end
    miss = miss + 1;
end
cntOK = (cleared >= S.PRM.MIN_SRC) && (cleared <= S.PRM.MAX_SRC);
chk.complete = (miss == 0) && cntOK;
chk.found = found; chk.cleared = cleared; chk.missing = miss;
if miss > 0, chk.reason = 'unfinished_channels';
elseif ~cntOK, chk.reason = 'source_count_inconsistent';
elseif cleared == S.PRM.MAX_SRC, chk.reason = '16_sources_cleared';
else, chk.reason = 'all_cleared_or_certified_empty'; end
end

function S = st_run(S)
S = st_scanPoint(S, 1); S.Vdone(1) = true;
guard = 0;
while true
    if ~isempty(S.err), break; end
    guard = guard + 1; if guard > 600, S = stErr(S, '主循环超过 600 轮'); break; end
    S = st_updateExclusions(S);
    need = false(1, S.COV.n);
    for ch = 1:20
        if S.CLR(ch) || ~isempty(S.EXCL{ch}) || S.DISC(ch), continue; end
        need = need | (S.VM(ch,:) == 0);
    end
    names = {}; pts = zeros(0,2);
    for k = find(need), names{end+1} = S.COV.name{k}; pts(end+1,:) = S.COV.P(k,:); end
    for ch = 1:20
        if S.DISC(ch) && ~S.CLR(ch), names{end+1} = sprintf('C%d', ch); pts(end+1,:) = st_candCenter(S, ch); end
    end
    if isempty(names), break; end
    ord = openRoute(S.CL.pos, names, pts);
    if numel(ord) > 1, S.follow = pts(strcmp(names, ord{2}),:); else, S.follow = []; end
    sel = ord{1}; k = find(strcmp(S.COV.name, sel), 1);
    if ~isempty(k)
        S = st_scanPoint(S, k);
    else
        S = st_resolveTarget(S, str2double(sel(2:end)));
        if isempty(S.err), S = st_opportunistic(S); end
    end
end
S.phase = 'completion_verification';
S = st_updateExclusions(S);
S.chk = st_completion(S);
end

function e = st_candCenter(S, ch)
o = S.OBS{ch};
if isempty(o), e = S.CL.pos; return; end
try
    [P, C] = localizeQ4(o, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.PRM.R0, S.PRM.RHO_MAX);
    if size(o,1) == 1
        A = 0; wx = 0; wy = 0;
        for k = 1:size(P,1)
            a = P(k,:); b = P(mod(k,size(P,1))+1,:);
            cr = a(1)*b(2)-b(1)*a(2);
            A = A+cr; wx = wx+(a(1)+b(1))*cr; wy = wy+(a(2)+b(2))*cr;
        end
        if abs(A) > 1e-8, e = [wx/(3*A) wy/(3*A)]; else, e = C(1:2); end
    else
        e = C(1:2);
    end
catch
    e = o(end,1:2);
end
end

% =====================================================================
%  绘图：与本地版 plotQ4 同构（同画布/配色/图层/图例/面板）
%  唯一差别：本地画真值；在线画“估计源”（位置=认证包围圆心或清除点，
%  定向用“定向认证”给出的可行定向区间画同款扇形）
% =====================================================================
function plotQ4Online(S, PRM, g)
%PLOTQ4ONLINE  问题四“在线对战”结果绘图（不画真值）
% 加固版要点：
%   1) 所有字段用 rf() 多候选名解析，缺字段走默认值 —— 绝不会因单个字段名不符而整图崩溃；
%   2) 扇形内联绘制（不依赖外部 drawSector），角度单位（度/弧度）自动识别；
%   3) 逐通道打印诊断：p / isDir / 角度区间 / 单位判定；并核对 srcEstimate 与 typeStat 的计数；
%   4) 每个外部依赖单独 try/catch，出错打印而不是静默吞掉。

if nargin < 3 || isempty(g), g = 1; end
fprintf('  [绘图] 第 %d 局：开始绘图（缺字段自动走默认值）\n', g);

% ================= 参数解析 =================
R0   = rf(PRM, {'R0','r0'}, 1800);
RMIN = rf(PRM, {'RHO_MIN','rhoMin','rmin'}, 1000);
RMAX = rf(PRM, {'RHO_MAX','rhoMax','rmax'}, 1500);
EPS  = rf(PRM, {'eps'}, 1.01*pi/180);
SIDE = rf(PRM, {'sides'}, 64);
PAD  = rf(PRM, {'pad'}, 0.01);
SAVE = logical(rf(PRM, {'saveFig'}, false));
FIGD = rf(PRM, {'figDir','figdir'}, 'figs');
STA  = rf(PRM, {'STA','sta','STATIONS','stations','Sites','sites','STA7'}, []);
if isempty(STA), STA = rf(S, {'STA','sta'}, []); end
if isempty(STA)
    fprintf('   [绘图诊断] 找不到站点字段（试过 STA/sta/STATIONS/stations/Sites/sites/STA7）。PRM 现有字段：\n');
    try, disp(fieldnames(PRM)); catch, fprintf('     (PRM 非结构体：%s)\n', class(PRM)); end
    fprintf('   → 站点与覆盖圆盘不绘制（扇形、轨迹照画）。\n');
end

% ================= 颜色 =================
C.region=[0.18 0.21 0.30]; C.cov=[0.36 0.60 0.92]; C.sta=[0.45 0.47 0.55];
C.path=[0.13 0.14 0.18];   C.scan=[0.20 0.42 0.86]; C.ok=[0.13 0.63 0.36];
C.bad=[0.83 0.20 0.24];    C.dir=[0.85 0.45 0.10];  C.omni=[0.20 0.55 0.85];
C.cert=[0.55 0.36 0.85];   % 认证包围圆（原 C.cert() 写法的正确形态）

% ================= 画布 =================
h.fig = figure('Color','w','Units','pixels','Position',[40 30 1280 780], ...
    'Name',sprintf('问题四 在线对战 | 第 %d 局',g),'NumberTitle','off','Renderer','painters');
h.ax = axes('Parent',h.fig,'Position',[0.050 0.080 0.680 0.855]); hold(h.ax,'on');
set(h.ax,'Color',[0.988 0.990 0.995],'Box','on','LineWidth',0.9,'FontSize',10,'Layer','top', ...
    'XColor',[0.35 0.35 0.38],'YColor',[0.35 0.35 0.38]);

th = linspace(0,2*pi,721);
plot(h.ax, R0*cos(th), R0*sin(th),'--','Color',C.region,'LineWidth',1.3);

% ---- 七站覆盖圆盘 ----
if ~isempty(STA)
    for i = 1:size(STA,1)
        try
            drawDiskClip(h.ax, STA(i,1), STA(i,2), RMIN, R0, C.cov, 0.07);
        catch ME
            fprintf('   [绘图诊断] drawDiskClip 站%02d 失败(%s)，改用普通圆盘。\n', i, ME.message);
            locDisk(h.ax, STA(i,1), STA(i,2), RMIN, C.cov, 0.07);
        end
    end
end

% ---- 覆盖集采样点 ----
COV = rf(S, {'COV'}, []);
CP  = rf(COV, {'P'}, []);
if ~isempty(CP)
    plot(h.ax, CP(:,1), CP(:,2),'s','MarkerSize',4.5, ...
         'MarkerEdgeColor',[0.55 0.58 0.68],'MarkerFaceColor','none');
end

% ---- 七站 ----
if ~isempty(STA)
    plot(h.ax, STA(:,1), STA(:,2),'^','MarkerSize',9,'LineWidth',1.4, ...
         'MarkerEdgeColor',C.sta,'MarkerFaceColor',[1 1 1]);
end

% ---- 轨迹（按虚拟时间着色）----
CL   = rf(S, {'CL'}, []);
L    = rf(CL, {'log'}, []);
hasL = false;
if ~isempty(L) && isfield(L,'x') && isfield(L,'y') && ~isempty(L.x)
    hasL = true;
    Lx = L.x(:); Ly = L.y(:);
    Lt = rf(L, {'t'}, (1:numel(Lx))'); Lt = Lt(:);
    if numel(Lt) ~= numel(Lx), Lt = 1:numel(Lx); Lt = Lt(:); end
    try
        patch('Parent',h.ax,'XData',[Lx; NaN],'YData',[Ly; NaN],'CData',[Lt; NaN], ...
              'FaceColor','none','EdgeColor','interp','LineWidth',2.2);
    catch ME
        fprintf('   [绘图诊断] 渐变轨迹失败(%s)，用单色轨迹。\n', ME.message);
        plot(h.ax, Lx, Ly,'-','Color',C.path,'LineWidth',2.0);
    end
    try, scatter(h.ax, Lx, Ly, 14, Lt, 'filled','MarkerFaceAlpha',0.40); catch, end
    if isfield(L,'ev') && ~isempty(L.ev)
        iS = L.ev==1; iOK = L.ev==2; iBad = L.ev==3;
        plot(h.ax, Lx(iS), Ly(iS),'o','MarkerSize',4,'MarkerEdgeColor',C.scan,'MarkerFaceColor','w');
        plot(h.ax, Lx(iOK), Ly(iOK),'p','MarkerSize',10,'MarkerEdgeColor',C.ok*0.65,'MarkerFaceColor',C.ok);
        plot(h.ax, Lx(iBad), Ly(iBad),'x','MarkerSize',7,'LineWidth',1.3,'Color',C.bad);
    end
end

% ================= 逐通道：估计源 + 定向扇形 =================
CLR = rf(S, {'CLR'}, false(1,20));
CLR = reshape(logical(CLR),1,[]);
if numel(CLR) < 20, CLR(20) = false; end
OBS = rf(S, {'OBS'}, {});

ndEst = 0; nSec = 0; nP = 0;
for ch = 1:20
    p = []; isDir = false; lo = []; len = [];
    try
        [p, isDir, lo, len] = srcEstimate(S, ch, PRM);
    catch ME
        fprintf('   [绘图诊断] ch%02d: srcEstimate 调用失败 -> %s\n', ch, ME.message);
        if contains(ME.message,'Undefined') || contains(ME.message,'未定义')
            fprintf('   → 判定为“函数不存在”，停止逐通道绘制。\n');
            break;
        end
        continue;
    end
    if isempty(p), continue; end
    nP   = nP + 1;
    clrC = CLR(ch);
    rr   = 0.18*R0;                       % 扇形半径（仅可视化）
    if isDir
        ndEst = ndEst + 1;
        [D1,D2,uTxt] = normArc(lo, len);
        fprintf('   [绘图诊断] ch%02d 认证为定向 | p=(%.0f,%.0f) | 区间 %.1f°~%.1f° (宽 %.1f°) | 单位判为%s | 已清除=%d\n', ...
                ch, p(1), p(2), D1, mod(D2,360), D2-D1, uTxt, clrC);
        if D2 - D1 > 1 && D2 - D1 < 359.5
            secPatch(h.ax, p, D1, D2, rr, C.dir, 0.20 + 0.30*clrC);
            am = (D1 + D2)/2;
            plot(h.ax, p(1)+[0 rr*cosd(am)], p(2)+[0 rr*sind(am)], '-', 'Color',C.dir*0.75, 'LineWidth',1.1);
            nSec = nSec + 1;
        else
            fprintf('   [绘图诊断] ch%02d 区间退化（宽 %.1f°），跳过扇形。\n', ch, D2-D1);
        end
        fc = [1 1 1]; if clrC, fc = C.dir; end
        plot(h.ax, p(1), p(2),'o','MarkerSize',11,'LineWidth',1.5, ...
             'MarkerEdgeColor',C.dir,'MarkerFaceColor',fc);
        text(h.ax, p(1)+26, p(2)-26, sprintf('ch%d 定向',ch),'FontSize',8.5,'FontWeight','bold','Color',C.dir);
    else
        fc = [1 1 1]; if clrC, fc = C.omni; end
        plot(h.ax, p(1), p(2),'o','MarkerSize',12,'LineWidth',1.5, ...
             'MarkerEdgeColor',C.omni,'MarkerFaceColor',fc);
    end
    if clrC
        try, drawDiskClip(h.ax, p(1), p(2), 20, R0, C.ok, 0.18, C.ok*0.85); catch, end
        if numel(OBS) >= ch && ~isempty(OBS{ch})
            try
                [~, CC] = localizeQ4(OBS{ch}, EPS, SIDE, PAD, R0, RMAX);
                tt = linspace(0,2*pi,181);
                plot(h.ax, CC(1)+CC(3)*cos(tt), CC(2)+CC(3)*sin(tt),'--','Color',C.cert,'LineWidth',1.4);
            catch ME2
                fprintf('   [绘图诊断] ch%02d 认证圆计算失败：%s\n', ch, ME2.message);
            end
        end
    else
        plot(h.ax, p(1), p(2),'x','MarkerSize',9,'LineWidth',1.6,'Color',C.bad);
    end
end

% ================= 起点 / 坐标轴 / 标题 =================
plot(h.ax, 0, 0,'o','MarkerSize',12,'LineWidth',2.2, ...
     'MarkerEdgeColor',[0.15 0.16 0.20],'MarkerFaceColor',[1.00 0.93 0.55]);
text(h.ax, 70, 70,'起点 O','FontSize',10.5,'FontWeight','bold','Color',[0.25 0.25 0.30]);
axis(h.ax,'equal'); LL = R0+300; xlim(h.ax,[-LL LL]); ylim(h.ax,[-LL LL]);
set(h.ax,'XTick',-1800:600:1800,'YTick',-1800:600:1800);
grid(h.ax,'on'); set(h.ax,'GridAlpha',0.10);
xlabel(h.ax,'x (m)'); ylabel(h.ax,'y (m)');

chk    = rf(S, {'chk'}, []);
nClr   = rf(chk, {'cleared'}, 0);
EXCL   = rf(S, {'EXCL'}, {});
nExcl  = numel(EXCL);
vt     = rf(CL, {'vt'}, 0);
title(h.ax, sprintf(['问题四 在线对战  |  清除 %d 个  排除 %d 个  |  虚拟用时 %.0f s，%.1f s/源  |  画出定向扇形 %d 个'], ...
      nClr, nExcl, vt, vt/max(nClr,1), nSec), ...
      'FontSize',11.5,'FontWeight','bold','Color',[0.13 0.14 0.18]);

% ---- 颜色条 ----
Tmax = 1; if hasL, Tmax = max([max(Lt) 1]); end
try, clim(h.ax,[0 Tmax]); catch, end
try
    h.cb = colorbar(h.ax);
    set(h.cb,'Position',[0.742 0.140 0.018 0.740],'FontSize',9.5,'Color',[0.30 0.30 0.34]);
    ylabel(h.cb,'已用虚拟时间 t (s)','FontSize',10);
catch ME
    fprintf('   [绘图诊断] colorbar 失败：%s\n', ME.message);
end

% ================= 计数核对（关键诊断）=================
ndStat = NaN; nuStat = NaN;
try
    [ndStat, nuStat] = typeStat(S);
catch ME
    fprintf('   [绘图诊断] typeStat 调用失败：%s\n', ME.message);
end
fprintf('   [绘图诊断] 计数核对：估计源 %d 个 | srcEstimate 判定向 %d 个 | typeStat 判定向 %s 个 | 实际画出扇形 %d 个\n', ...
        nP, ndEst, num2str(ndStat), nSec);
if ~isnan(ndStat) && ndStat ~= ndEst
    fprintf('   ⚠ 两处“认证为定向”计数不一致 —— 图上扇形个数由 srcEstimate 的 isDir 决定，这就是扇形缺失的直接原因。\n');
end

% ================= 右侧面板 =================
certN = rf(S, {'cert'}, 0);      halve = rf(S, {'halve'}, 0);
backO = rf(S, {'backOver'}, 0);  relau = rf(S, {'relaunch'}, 0);
Vd    = rf(S, {'Vdone'}, []);    nVd   = 0;
if ~isempty(Vd), nVd = sum(logical(Vd)); end
CS    = rf(S, {'CS'}, []);       gap   = rf(CS, {'maxGap'}, NaN);
nCov  = rf(COV, {'n'}, size(CP,1));
req   = rf(CL, {'requests'}, 0); ret   = rf(CL, {'retries'}, 0);
moved = rf(CL, {'moved'}, 0);    nMeas = rf(CL, {'nMeas'}, 0);  nSw = rf(CL, {'nSw'}, 0);
remR  = rf(CL, {'remainingReal'}, NaN); tEnt = rf(CL, {'tEnter'}, []);
if ~isempty(tEnt)
    try, remTxt = sprintf('%.0f s', max(0, remR - toc(tEnt))); catch, remTxt = '-'; end
else
    remTxt = '-';
end
reason = rf(chk, {'reason'}, '-');  compl = rf(chk, {'complete'}, 0);
if isnan(gap), gapTxt = '-'; else, gapTxt = sprintf('%.1f°', gap); end
if isnan(ndStat), ndTxt = '-'; else, ndTxt = sprintf('%d', ndStat); end
if isnan(nuStat), nuTxt = '-'; else, nuTxt = sprintf('%d', nuStat); end

ex = nExcl;
panel = {'\bf运行结果（在线）\rm', ...
    sprintf('成功清除   %d 个', nClr), ...
    sprintf('平均定位清除时间'), ...
    sprintf('           %.1f s/个', vt/max(nClr,1)), ...
    sprintf('虚拟总用时 %.0f s', vt), ...
    sprintf('行走里程   %.0f m', moved), ...
    sprintf('检测次数   %d', nMeas), ...
    sprintf('换频次数   %d', nSw), ...
    sprintf('认证清除   %d 次', certN), ...
    sprintf('减半步数   %d', halve), ...
    sprintf('越界收紧   %d 次', backO), ...
    sprintf('重起链     %d 次', relau), ...
    sprintf('排除频道   %d', ex), ...
    sprintf('覆盖点到达 %d / %d', nVd, nCov), ...
    ' ', '\bf类型判定（认证）\rm', ...
    sprintf('认证为定向 %s', ndTxt), ...
    sprintf('无定向证据 %s', nuTxt), ...
    sprintf('覆盖核验隙角 %s', gapTxt), ...
    ' ', '\bf接口统计\rm', ...
    sprintf('请求次数   %d（重试 %d）', req, ret), ...
    sprintf('剩余现实时间 %s', remTxt), ...
    ' ', '\bf完成性核验\rm', ...
    sprintf('结果       %s', reason), ...
    sprintf('通过       %d', double(compl)), ...
    ' ', sprintf('真值不由接口返回'), ...
    ' ', sprintf('绘制于 %s', char(datetime('now','Format','yyyy-MM-dd HH:mm')))};
annotation(h.fig,'textbox',[0.782 0.06 0.204 0.87],'String',panel,'FontSize',9.2, ...
    'Color',[0.20 0.21 0.25],'Interpreter','tex','EdgeColor',[0.86 0.88 0.92], ...
    'LineWidth',1.0,'BackgroundColor',[0.976 0.981 0.992],'VerticalAlignment','top');

% ================= 保存 =================
if SAVE
    if ~exist(FIGD,'dir'), mkdir(FIGD); end
    nm = fullfile(FIGD, sprintf('q4_online_game%02d.png', g));
    try
        set(h.fig,'PaperPositionMode','auto'); print(h.fig,'-dpng','-r200',nm);
        fprintf('   图已保存：%s\n', nm);
    catch ME
        fprintf('   ⚠ 图保存失败：%s\n', ME.message);
    end
end
end

% ===================== 局部子函数 =====================
function v = rf(s, names, dflt)
%RF  按候选名列表取字段；结构体/对象均可；找不到或为空 -> 返回默认值
v = dflt;
if isempty(s), return; end
for i = 1:numel(names)
    nm = names{i};
    try
        if isstruct(s)
            if isfield(s,nm), t = s.(nm); else, t = []; end
        elseif isobject(s)
            if isprop(s,nm), t = s.(nm); else, t = []; end
        else
            t = [];
        end
        if ~isempty(t), v = t; return; end
    catch
    end
end
end

function secPatch(ax, p, a1, a2, rr, col, alpha)
%SECPATCH  以 p 为顶点、角度区间 [a1,a2]（度）画实心扇形
a = linspace(a1, a2, 181);
patch('Parent',ax, 'XData',[p(1), p(1)+rr*cosd(a)], 'YData',[p(2), p(2)+rr*sind(a)], ...
      'FaceColor',col, 'FaceAlpha',alpha, 'EdgeColor',col*0.75, 'LineWidth',1.2);
end

function [D1,D2,uTxt] = normArc(a1, a2)
%NORMARC  把 srcEstimate 返回的 (lo,len) 归一成度制区间 [D1,D2]，并自动识别单位
if isempty(a1) || isempty(a2), D1 = 0; D2 = 0; uTxt = '空'; return; end
w = abs(a2 - a1);
if w > 20
    isRad = false; uTxt = '度';
elseif w > 0.2 && w <= 3.2
    isRad = true;  uTxt = '弧度';
else
    isRad = (max(abs([a1 a2])) <= 2*pi + 1e-6);
    if isRad, uTxt = '弧度(兜底)'; else, uTxt = '度(兜底)'; end
end
if isRad, a1 = a1*180/pi; a2 = a2*180/pi; end
a2 = a1 + mod(a2 - a1, 360);          % 视 len 为“宽度”
if abs(a2-a1) < 1e-9, a2 = a1 + 360; end
D1 = mod(a1,360); D2 = a2;
end

function locDisk(ax, cx, cy, r, col, alpha)
%LOCDISK  圆盘兜底绘制（不按 R0 裁剪）
tt = linspace(0,2*pi,721);
patch('Parent',ax,'XData',cx+r*cos(tt),'YData',cy+r*sin(tt), ...
      'FaceColor',col,'FaceAlpha',alpha,'EdgeColor',col*0.8,'LineWidth',0.6);
end

function [p, isDir, lo, len] = srcEstimate(S, ch, PRM)
p = []; isDir = false; lo = 0; len = 0;
if isempty(S.OBS{ch}), return; end
try
    [P, Cc] = localizeQ4(S.OBS{ch}, PRM.eps, PRM.sides, PRM.pad, PRM.R0, PRM.RHO_MAX);
catch
    return;
end
if S.CLR(ch) && ~any(isnan(S.CLRPOS(ch,:)))
    p = S.CLRPOS(ch,:);
elseif size(P,1) >= 3
    p = Cc(1:2);
else
    return;
end
if S.TYP(ch) == 1 && ~any(isnan(S.THETA(ch,:)))
    isDir = true; lo = S.THETA(ch,1); len = mod(S.THETA(ch,2)-lo, 360);
    if len <= 0 || len > 180, len = 180; end
end
end

function drawSector(ax, c, th, rad, col, alpha)
tt = linspace((th-90)*pi/180, (th+90)*pi/180, 61);
patch('Parent',ax,'XData',[c(1), c(1)+rad*cos(tt), c(1)], 'YData',[c(2), c(2)+rad*sin(tt), c(2)], ...
      'FaceColor',col,'FaceAlpha',alpha,'EdgeColor','none');
end

function drawDiskClip(ax, cx, cy, r, R0, col, alpha, edgeCol)
if nargin < 8 || isempty(edgeCol), edgeCol = 'none'; end
D = hypot(cx, cy);
if D < 1e-12
    rr = min(r,R0); t = linspace(0,2*pi,181);
    patch('Parent',ax,'XData',rr*cos(t),'YData',rr*sin(t),'FaceColor',col,'FaceAlpha',alpha,'EdgeColor',edgeCol); return;
end
if D + r <= R0 + 1e-9
    t = linspace(0,2*pi,181);
    patch('Parent',ax,'XData',cx+r*cos(t),'YData',cy+r*sin(t),'FaceColor',col,'FaceAlpha',alpha,'EdgeColor',edgeCol); return;
end
if D >= R0 + r, return; end
th0 = atan2(cy,cx);
bR = acos(max(min((D^2+R0^2-r^2)/(2*D*R0),1),-1));
ph = acos(max(min((D^2+r^2-R0^2)/(2*D*r),1),-1));
t1 = linspace(th0-bR, th0+bR, 181); t2 = linspace(th0+pi-ph, th0+pi+ph, 181);
patch('Parent',ax,'XData',[R0*cos(t1), cx+r*cos(t2)],'YData',[R0*sin(t1), cy+r*sin(t2)], ...
      'FaceColor',col,'FaceAlpha',alpha,'EdgeColor',edgeCol);
end

function s = gdef(s0, name, def)
if isstruct(s0) && isfield(s0, name) && ~isempty(s0.(name)), s = s0.(name); else, s = def; end
end
function s = safeJson(v)
try, s = jsonencode(v); catch, s = '<jsonencode 失败>'; end
end
function s = shorten(t, n)
t = regexprep(char(t), '\s+', ' ');
if numel(t) > n, s = [t(1:n) ' ...']; else, s = t; end
end
function opt = mkOpt(t)
try
    opt = matlab.net.http.HTTPOptions('ConnectTimeout', t, 'Timeout', t+3);
catch
    try, opt = matlab.net.http.HTTPOptions('ConnectTimeout', t);
    catch, opt = matlab.net.http.HTTPOptions; end
end
end
