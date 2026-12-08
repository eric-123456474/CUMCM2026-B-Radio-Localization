function ProbB_Q3_Online(teamId, baseUrl, cfg)
% =====================================================================
%  2026 CUMCM B 题 问题三 —— 在线对战客户端
%  “七点协同搜索 + 认证清除(certified clearance)”策略
%  （策略层与 ProbB_Q3_Local.m 逐函数一致；通信层严格按附件2）
% ---------------------------------------------------------------------
%  用法（队号不写死在代码里：运行时手动输入，或作为第一个参数传入）：
%     ProbB_Q3_Online
%     ProbB_Q3_Online('2026XXXXXXXX', 'http://127.0.0.1:2026')
%     ProbB_Q3_Online('2026XXXXXXXX', 'http://127.0.0.1:2026', struct('saveFig',false))
%
%  ★ 使用前：模拟器里点“问题3演练/正式测试”→确认开始→等 5 秒倒计时结束（接口才开放）。
%  ★ 一局测试只能 /enter 一次；正式测试每问只有 3 次机会，先用演练测试跑通。
%  ★ 兼容 MATLAB R2016b 及以上（clim 已替换为 caxis）。
% =====================================================================
if nargin < 1 || isempty(teamId)
    teamId = input('请输入队号：', 's');   % 运行时手动输入，不再硬编码
    teamId = strtrim(char(teamId));
end
if isnumeric(teamId), teamId = num2str(teamId); end
teamId = strtrim(char(teamId));
if isempty(teamId)
    error('q3:input', '队号不能为空：请重新运行并在提示后输入队号，或以第一个参数传入。');
end
if nargin < 2 || isempty(baseUrl), baseUrl = 'http://127.0.0.1:2026'; end
if nargin < 3, cfg = struct(); end
PRM = q3cfg(cfg);
if PRM.games ~= 1
    fprintf(2, '  注意：在线一局测试只能 /enter 一次，games 已强制为 1。\n');
    PRM.games = 1;
end
clc;
Q  = 1800*[cosd(30) sind(30)];
dQ = min(sqrt(sum((PRM.STA - Q).^2, 2)));
fprintf('\n==== 问题三 在线对战（七点协同搜索 + 认证清除）====\n');
fprintf('  队号 %s\n  地址 %s\n', teamId, baseUrl);
fprintf('  基础站 7 点（原点 + 正六边形 d=%.0f m），ρmin=%.0f m，目标区 R0=%.0f m\n', ...
        PRM.STA(2,1), PRM.RHO_MIN, PRM.R0);
fprintf('  覆盖最坏点 Q=(%.1f, %.1f)，距最近站 %.1f m（余量 %.1f m）\n', Q(1), Q(2), dQ, PRM.RHO_MIN - dQ);
fprintf('  认证阈值 %.2f m（清除半径 %.0f m）；示向误差 %.2f°；κ=%.5f；减半步数上限 %d\n', ...
        PRM.Rclr, PRM.CLEAR_R, PRM.eps, contractionFactor(PRM.eps), PRM.maxHalve);
fprintf('  ★ 请先在模拟器里点“问题3演练测试”→确认开始→等 5 秒倒计时结束。\n');

% ---------------- 通信层：等接口 → /enter ----------------
CL = netNew(teamId, baseUrl, PRM);
CL = netWait(CL);
CL = netEnter(CL);

% ---------------- 策略主循环 ----------------
S  = stNew(CL, PRM);
t0 = tic;
S  = st_run(S);
el = toc(t0);
CL = S.CL;

% ---------------- 收尾 /exit ----------------
if ~CL.exited && ~CL.uncertain
    try
        CL = netExit(CL);
    catch ME
        fprintf(2, '  /exit 失败：%s\n', ME.message);
    end
elseif CL.uncertain
    fprintf(2, ['  ⚠ 存在结果不确定的请求：按附件2 §5.3 不再发送新动作（含 /exit）。' ...
                '请在模拟器界面手工中止或等待窗口超时。\n']);
end
S.CL = CL;

% ---------------- 统计 ----------------
chk = S.chk;
fprintf(['\n本局结果：清除 %d 个频道，发现 %d 个，排除 %d 个 | 虚拟用时 %.1f s（%.1f s/源），' ...
         '行走 %.0f m，检测 %d 次，换频 %d 次，减半 %d 步，认证清除 %d 次，站到 %d/7，用时 %.1f s\n'], ...
        chk.cleared, chk.found, sum(~cellfun(@isempty, S.EXCL)), CL.vt, ...
        CL.vt/max(chk.cleared,1), CL.moved, CL.nMeas, CL.nSw, S.halve, S.cert, ...
        sum(S.doneSta), el);
if ~isempty(S.err)
    fprintf(2, '  ⚠ 策略中止：%s\n', S.err);
end
if chk.complete
    fprintf('  ★ 完成性核验通过（%s）\n', chk.reason);
else
    fprintf(2, '  ⚠ 完成性核验未通过（%s）：未完成频道 %d 个\n', chk.reason, chk.missing);
end
fprintf('  网络请求 %d 次（重试 %d 次），剩余现实时间约 %.0f s\n', ...
        CL.requests, CL.retries, max(0, CL.remainingReal - toc(CL.tEnter)));

netDump(CL);
if ~isempty(PRM.plotGames) && ismember(1, PRM.plotGames)
    try
        plotQ3Online(S, PRM, 1);
    catch ME
        fprintf(2, '  ⚠ 绘图失败（不影响本局结果与日志）：%s\n', ME.message);
    end
end
end

% =====================================================================
%  配置
% =====================================================================
function PRM = q3cfg(cfg)
H = 600*sqrt(3);
def = struct('R0',1800, 'RHO_MIN',1000, 'RHO_MAX',1500, 'CLEAR_R',20, 'NEAR_R',5, ...
    'eps',1.01, 'sides',64, 'pad',0.01, 'Rclr',19.95, 'fwd',750, 'side',400, ...
    'maxHalve',12, 'oppR',1200, 'MIN_SRC',10, 'MAX_SRC',16, ...
    'STA',[0 0; 1200 0; 600 H; -600 H; -1200 0; -600 -H; 600 -H], ...
    'games',1, 'plotGames',1, 'saveFig',true, 'figDir','figs', ...
    'logDir','runs_q3', 'waitS',300, 'netRetries',3, 'backoff',0.5, 'timeout',10, ...
    'reserveReal',15, 'reserveVirt',1.0, 'verbose',true);
f = fieldnames(def);
for i = 1:numel(f)
    if ~isfield(cfg,f{i}) || isempty(cfg.(f{i})), cfg.(f{i}) = def.(f{i}); end
end
PRM = cfg;
end

function k = contractionFactor(epsdeg)
% 距离上界减半系数 κ(ε)=sqrt(5/4-cos ε)；ε=1.01° -> 0.50016
k = sqrt(1.25 - cosd(epsdeg));
end

% =====================================================================
%  在线通信层（严格按附件2 §5）
% =====================================================================
function CL = netNew(teamId, baseUrl, PRM)
CL = struct();
CL.teamId  = char(teamId);
CL.baseUrl = regexprep(char(baseUrl), '/+$', '');
CL.PRM = PRM;
CL.tag = [datestr(now,'HHMMSS') num2str(randi(999))];
CL.seq = 0; CL.entered = false; CL.exited = false; CL.uncertain = false;
CL.virtualMax = []; CL.remainingReal = []; CL.tEnter = [];
CL.requests = 0; CL.retries = 0;
CL.err = '';
CL.pos = [0 0]; CL.ch = 1; CL.vt = 0; CL.moved = 0;
CL.nMeas = 0; CL.nSw = 0; CL.nClrOK = 0; CL.nClrFail = 0;
CL.log = struct('x',0,'y',0,'t',0,'ev',0);
CL.net = {};
end

function CL = netWait(CL)
t0 = tic; open = false; code = -1;
while toc(t0) < CL.PRM.waitS
    [code, err] = netProbe([CL.baseUrl '/enter'], CL.PRM.timeout);
    if any(code == [405 400 200]), open = true; break; end
    if CL.PRM.verbose
        if isempty(err)
            fprintf('  [%5.0f s] HTTP %d，继续等接口开放…\n', toc(t0), code);
        else
            fprintf('  [%5.0f s] 接口未开放（%s）\n', toc(t0), shorten(err,60));
        end
    end
    pause(2);
end
if ~open
    error('q3:net', ['等待 %d s 接口仍未开放。请先在模拟器里开始一局测试' ...
        '（“问题3演练测试”→确认→等 5 秒倒计时结束），再重跑本程序。'], CL.PRM.waitS);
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
CL.entered   = true;
CL.tEnter    = tic;
CL.remainingReal = gdef(r,'remaining_real_duration_s', 1200);
CL.virtualMax    = gdef(r,'max_virtual_duration_s', 360000);
CL.vt            = gdef(r,'virtual_time_s', 0);
CL.pos = [0 0]; CL.ch = 1;
CL = logPush(CL, [0 0], 0);
fprintf('  [/enter] accepted=true  remaining_real=%.0f s  max_virtual=%.0f s\n', ...
        CL.remainingReal, CL.virtualMax);
end

function CL = netExit(CL)
[CL, r] = netSend(CL, '/exit', struct(), 0);
CL.exited = true;
CL = logPush(CL, CL.pos, 4);
fprintf('  [/exit] exit_reason=%s  虚拟用时 %.1f s  行走 %.0f m  检测 %d 次\n', ...
        gdef(r,'exit_reason',''), CL.vt, CL.moved, CL.nMeas);
end

function [CL, r] = netSend(CL, path, fields, costGuess)
if ~isempty(CL.err), r = struct(); return; end
if CL.uncertain
    CL.err = '上一请求结果不确定，按规范禁止再发送新动作';
    r = struct(); return;
end
if CL.exited
    CL.err = '已 /exit，不再发送动作'; r = struct(); return;
end
if ~any(strcmp(path, {'/enter','/exit'}))
    if ~isempty(CL.virtualMax) && CL.vt + costGuess >= CL.virtualMax - CL.PRM.reserveVirt
        CL.err = sprintf('虚拟时间预算不足（vt=%.1f + %.1f >= %.1f）', ...
                         CL.vt, costGuess, CL.virtualMax);
        r = struct(); return;
    end
    if ~isempty(CL.tEnter) && toc(CL.tEnter) >= CL.remainingReal - CL.PRM.reserveReal
        CL.err = sprintf('现实时间预留已到（t=%.1f s / remaining=%.0f s）', ...
                         toc(CL.tEnter), CL.remainingReal);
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
    CL = netLog(CL, struct('kind','request','path',path,'request_id',rid, ...
                           'attempt',attempt,'payload',payload));
    [code, body, ok, trErr, r] = netPost(CL, path, payload);
    if trErr
        CL.retries = CL.retries + 1;
        CL = netLog(CL, struct('kind','transport_error','path',path,'request_id',rid, ...
                               'attempt',attempt,'error',body));
        if attempt < CL.PRM.netRetries
            pause(CL.PRM.backoff * attempt);
            continue;
        end
        CL.uncertain = true;
        CL.err = sprintf('传输层连续 %d 次失败：%s', CL.PRM.netRetries, shorten(body,120));
        r = struct(); return;
    end
    CL = netLog(CL, struct('kind','response','path',path,'request_id',rid, ...
                           'attempt',attempt,'http_status',code,'body',body));
    if ok
        v = gdef(r,'virtual_time_s', CL.vt);
        if ~isempty(v) && ~isnan(v)
            if v + 1e-6 < CL.vt
                CL.err = '被接受响应的虚拟时钟倒退'; r = struct(); return;
            end
            CL.vt = v;
        end
        return;
    end
    switch code
        case 200
            CL.err = sprintf('%s 未执行：HTTP 200, accepted=false', path);
        case 409
            CL.err = sprintf('同一 request_id 对应了不同动作（HTTP 409）：%s', rid);
        case {413, 415}
            CL.err = sprintf('HTTP %d：请求体过大或 Content-Type 不受支持', code);
        case {429, 500}
            if attempt < CL.PRM.netRetries
                pause(CL.PRM.backoff * attempt); continue;
            end
            CL.err = sprintf('HTTP %d 重试耗尽：%s', code, shorten(body,120));
        otherwise
            CL.err = sprintf('%s 未执行：HTTP %d，%s', path, code, shorten(body,120));
    end
    r = struct(); return;
end
end

function [code, body, ok, trErr, resp] = netPost(CL, path, payload)
code = -1; body = ''; ok = false; trErr = false; resp = struct();
try
    opt  = weboptions('MediaType','application/json','Timeout',CL.PRM.timeout);
    resp = webwrite([CL.baseUrl path], payload, opt);
    code = 200;
    ok   = isfield(resp,'accepted') && isequal(resp.accepted, true);
    body = safeJson(resp);
catch ME
    [code, body] = netErrInfo(ME);
    if code < 0
        trErr = true; body = ME.message;
    end
end
end

function [code, body] = netErrInfo(ME)
code = -1; body = '';
try
    if isa(ME,'matlab.net.http.HTTPException') && ~isempty(ME.Response)
        code = double(ME.Response.StatusCode);
        d = ME.Response.Body.Data;
        if isstruct(d) || iscell(d)
            body = safeJson(d);
        elseif ~isempty(d)
            body = native2unicode(uint8(d(:)'),'UTF-8');
        end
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
[CL, r] = netSend(CL, '/measure', ...
    struct('position', struct('x',p(1),'y',p(2)), 'channel', ch), cost);
if ~isempty(CL.err), return; end
res = gdef(r,'measure_result','');
if ~any(strcmp(res, {'direction','near','no_signal'}))
    CL.err = sprintf('未知 measure_result：%s', res); return;
end
if strcmp(res,'direction')
    brg = gdef(r,'svd_deg', NaN);
    if ~(brg >= 0 && brg < 360)
        CL.err = 'svd_deg 不在 [0,360)'; return;
    end
end
CL.moved = CL.moved + norm(p - CL.pos);
if ch ~= CL.ch, CL.nSw = CL.nSw + 1; end
CL.pos = p; CL.ch = ch; CL.nMeas = CL.nMeas + 1;
CL = logPush(CL, p, 1);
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
[CL, r] = netSend(CL, '/clear', ...
    struct('position', struct('x',p(1),'y',p(2)), 'channel', ch), cost);
if ~isempty(CL.err), return; end
rs = gdef(r,'clear_result','');
if ~any(strcmp(rs, {'success','no_target_in_range'}))
    CL.err = sprintf('未知 clear_result：%s', rs); return;
end
ok = strcmp(rs,'success');
CL.moved = CL.moved + norm(p - CL.pos);
CL.pos = p;
if ok, CL.nClrOK = CL.nClrOK + 1; else, CL.nClrFail = CL.nClrFail + 1; end
CL = logPush(CL, p, 2 + ~ok);
if CL.PRM.verbose
    fprintf('  [%7.1f s] /clear  (%7.1f,%7.1f) ch%2d -> %s\n', CL.vt, p(1), p(2), ch, rs);
end
end

function CL = netLog(CL, ev)
CL.net{end+1} = ev; %#ok<AGROW>
end

function netDump(CL)
if ~exist(CL.PRM.logDir,'dir'), mkdir(CL.PRM.logDir); end
fp = fullfile(CL.PRM.logDir, sprintf('q3_online_%s.jsonl', CL.tag));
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

function CL = logPush(CL, p, ev)
CL.log.x(end+1,1) = p(1); CL.log.y(end+1,1) = p(2);
CL.log.t(end+1,1) = CL.vt; CL.log.ev(end+1,1) = ev;
end

% =====================================================================
%  保守定位几何
% =====================================================================
function P = outerPoly(c, r, sides)
vr = r/cos(pi/sides);
a  = ((1:sides)' - 0.5)*2*pi/sides;
P  = c + vr*[cos(a), sin(a)];
end

function Q = clipHP(P, n, lim)
if size(P,1) < 1, Q = zeros(0,2); return; end
Q = zeros(size(P,1)+2, 2); q = 0;
m = size(P,1); prev = P(m,:);
gp = n(1)*prev(1) + n(2)*prev(2) - lim;
for i = 1:m
    cur = P(i,:);
    gc = n(1)*cur(1) + n(2)*cur(2) - lim;
    if (gp <= 0) ~= (gc <= 0)
        den = gp - gc;
        if den ~= 0, q = q + 1; Q(q,:) = prev + (gp/den)*(cur - prev); end
    end
    if gc <= 0, q = q + 1; Q(q,:) = cur; end
    prev = cur; gp = gc;
end
Q = Q(1:q,:);
if size(Q,1) > 1
    keep = [true; sqrt(sum(diff(Q).^2, 2)) > 1e-9];
    Q = Q(keep,:);
    if size(Q,1) > 1 && norm(Q(1,:) - Q(end,:)) < 1e-9, Q(end,:) = []; end
end
end

function P = cutSector(P, p, brg, epsdeg, pad)
lo = (brg - epsdeg)*pi/180; hi = (brg + epsdeg)*pi/180;
ul = [cos(lo) sin(lo)]; uu = [cos(hi) sin(hi)];
P = clipHP(P, [ul(2) -ul(1)], ul(2)*p(1) - ul(1)*p(2) + pad);
if size(P,1) >= 3
    P = clipHP(P, [-uu(2) uu(1)], -uu(2)*p(1) + uu(1)*p(2) + pad);
end
end

function P = feasiblePoly(obs, epsdeg, sides, pad, R0, RHO_MAX)
P = outerPoly([0 0], R0 + pad, sides);
nrm = [cos((0:sides-1)'*2*pi/sides), sin((0:sides-1)'*2*pi/sides)];
for i = 1:size(obs,1)
    p = obs(i,1:2);
    P = cutSector(P, p, obs(i,3), epsdeg, pad);
    if size(P,1) < 3, P = zeros(0,2); return; end
    for k = 1:sides
        nn = nrm(k,:);
        P = clipHP(P, nn, nn(1)*p(1) + nn(2)*p(2) + RHO_MAX + pad);
    end
    if size(P,1) < 3, P = zeros(0,2); return; end
end
end

function P = narrowNoSig(P, first, negPos, epsdeg, pad, RHO_MIN)
if isempty(negPos) || size(P,1) < 3, return; end
er = epsdeg*pi/180; cs = cos(er);
if cs <= 0 || pad < 0, return; end
p0 = first(1:2);
u  = [cos(first(3)*pi/180) sin(first(3)*pi/180)]; v = [-u(2) u(1)];
sl = tan(er); ic = pad/cs; ssn = 1 + sl^2;
prj = (P - p0)*u';
lo0 = min(prj); hi0 = max(prj);
rlim = RHO_MIN - 0.1; marg = max(1e-7, pad*0.001);
forb = zeros(0,2);
for i = 1:size(negPos,1)
    rel = negPos(i,:) - p0; L = rel*u'; T = rel*v';
    lo = lo0; hi = hi0; ok = true;
    for sg = [-1 1]
        res = T - sg*ic - sg*sl*L;
        msq = res^2/ssn; hw2 = (rlim^2 - msq)/ssn;
        if hw2 <= 0, ok = false; break; end
        cen = (L + sg*sl*T - sl*ic)/ssn; hw = sqrt(hw2);
        lo = max(lo, cen - hw + marg); hi = min(hi, cen + hw - marg);
    end
    if ~ok || lo >= hi, continue; end
    for t = [lo hi]
        for sg = [-1 1]
            x = p0 + t*u + sg*(sl*t + ic)*v;
            if norm(x - negPos(i,:)) > rlim, ok = false; break; end
        end
        if ~ok, break; end
    end
    if ok, forb(end+1,:) = [lo hi]; end %#ok<AGROW>
end
if isempty(forb), return; end
forb = sortrows(forb);
mg = forb(1,:);
for i = 2:size(forb,1)
    if forb(i,1) <= mg(end,2)
        mg(end,2) = max(mg(end,2), forb(i,2));
    else
        mg(end+1,:) = forb(i,:); %#ok<AGROW>
    end
end
rem = zeros(0,2); cur = lo0;
for i = 1:size(mg,1)
    if mg(i,1) > cur, rem(end+1,:) = [cur mg(i,1)]; end %#ok<AGROW>
    cur = max(cur, mg(i,2));
end
if cur < hi0, rem(end+1,:) = [cur hi0]; end
if isempty(rem), P = zeros(0,2); return; end
rlo = rem(1,1) - pad; rhi = rem(end,2) + pad; o = p0*u';
P = clipHP(P, u, o + rhi);
if size(P,1) >= 3, P = clipHP(P, -u, -o - rlo); end
end

function [P, C] = localize(obs, epsdeg, sides, pad, negPos, R0, RHO_MAX, RHO_MIN)
P = feasiblePoly(obs, epsdeg, sides, pad, R0, RHO_MAX);
if size(P,1) < 3, error('q3:geo','有效观测的保守交集为空'); end
for i = 1:size(obs,1)
    pa = obs(i,1:2);
    for j = 1:size(negPos,1)
        off = negPos(j,:) - pa; sep = norm(off);
        if sep <= 1e-7, continue; end
        nn = off/sep;
        P = clipHP(P, nn, nn(1)*pa(1) + nn(2)*pa(2) + sep/2 + pad);
        if size(P,1) < 3, error('q3:geo','正负测量的接收半径次序约束为空'); end
    end
end
P = narrowNoSig(P, obs(1,:), negPos, epsdeg, pad, RHO_MIN);
if size(P,1) < 3, error('q3:geo','无信号裁剪后区域为空'); end
C = mecCircle(P, pad);
end

function C = mecCircle(P, pad)
n = size(P,1); c = P(1,:); r = 0;
for i = 2:n
    p = P(i,:);
    if norm(p - c) <= r, continue; end
    c = p; r = 0;
    for j = 1:i-1
        q = P(j,:);
        if norm(q - c) <= r, continue; end
        if r == 0
            c = (p + q)/2; r = norm(p - c);
        else
            [c, r] = twoBoundary(P(1:j,:), p, q);
        end
    end
end
r = max(sqrt(sum((P - c).^2, 2))) + pad;
C = [c r];
end

function [c, r] = twoBoundary(pts, p, q)
[c, r] = diamCircle(p, q);
pq = q - p; bL = []; bR = []; sL = []; sR = []; rL = inf; rR = inf;
for i = 1:size(pts,1)
    x = pts(i,:);
    if norm(x - c) <= r, continue; end
    [cc, rr] = circum2(p, q, x);
    if isnan(rr), continue; end
    sc = pq(1)*(cc(2)-p(2)) - pq(2)*(cc(1)-p(1));
    sd = pq(1)*(x(2)-p(2))  - pq(2)*(x(1)-p(1));
    if sd > 0 && (isempty(sL) || sc > sL), bL = cc; rL = rr; sL = sc;
    elseif sd < 0 && (isempty(sR) || sc < sR), bR = cc; rR = rr; sR = sc; end
end
if isempty(bL) && isempty(bR), return; end
if isempty(bL), c = bR; r = rR; return; end
if isempty(bR), c = bL; r = rL; return; end
if rL <= rR, c = bL; r = rL; else, c = bR; r = rR; end
end

function [c, r] = diamCircle(p, q)
c = (p + q)/2; r = norm(p - c);
end

function [cen, rad] = circum2(a, b, cc)
u = b - a; v = cc - a;
det2 = 2*(u(1)*v(2) - u(2)*v(1));
if abs(det2) <= 1e-13*max(1, norm(u)*norm(v)), cen = [NaN NaN]; rad = NaN; return; end
u2 = u*u'; v2 = v*v';
cen = a + [(v(2)*u2 - u(2)*v2)/det2, (u(1)*v2 - v(1)*u2)/det2];
rad = max([norm(cen-a) norm(cen-b) norm(cen-cc)]);
end

function [tgt, nb] = halfStep(pos, brg, bound, epsdeg, pad)
tgt = pos + (bound/2)*[cosd(brg) sind(brg)];
nb  = contractionFactor(epsdeg)*bound + pad;
end

function [a, b] = secondPtCand(obs1, fwd, side)
u = [cosd(obs1(3)) sind(obs1(3))]; v = [-u(2) u(1)];
cen = obs1(1:2) + fwd*u;
a = cen + side*v; b = cen - side*v;
end

function [anc, bnd] = refineAnchor(P, cc, cr, cur, epsdeg, pad, Rclr, RHO_MIN)
bnd = max(sqrt(sum((P - cc).^2, 2))) + pad;
anc = cc;
if size(P,1) < 2 || cr < 35, return; end
dm = 0; L = P(1,:); R = P(1,:);
for i = 1:size(P,1)
    for j = i+1:size(P,1)
        dd = norm(P(i,:) - P(j,:));
        if dd > dm, dm = dd; L = P(i,:); R = P(j,:); end
    end
end
if dm < 1e-5, return; end
along = (R - L)/dm; acr = [-along(2) along(1)];
w = max(P*acr') - min(P*acr');
if dm < 3*max(w, 1e-5), return; end
hyp = L + ((0.05:0.15:0.95)')*(R - L);
cand = cc;
for off = [20 40 80]
    cand(end+1,:) = cc + off*acr; cand(end+1,:) = cc - off*acr;
end
tw = 1; if (cur - cc)*along' < 0, tw = -1; end
ec = cc + tw*cr*0.5*along;
for off = [20 40 80]
    cand(end+1,:) = ec + off*acr; cand(end+1,:) = ec - off*acr;
end
bl = [inf inf inf inf];
for i = 1:size(cand,1)
    b = max(sqrt(sum((P - cand(i,:)).^2, 2))) + pad;
    if b >= RHO_MIN - 0.1, continue; end
    out = zeros(0,1);
    for h = 1:size(hyp,1)
        for e = [-0.99 0 0.99]
            out(end+1,1) = predTravel(P, cand(i,:), b, hyp(h,:), e, cur, epsdeg, pad, Rclr); %#ok<AGROW>
        end
    end
    key = [0.8*mean(out) + 0.2*max(out), norm(cur - cand(i,:)), cand(i,1), cand(i,2)];
    if lexless(key, bl), bl = key; anc = cand(i,:); bnd = b; end
end
end

function T = predTravel(P, anchor, bound, hyp, err, cur, epsdeg, pad, Rclr)
T = norm(cur - anchor);
for st = 1:12
    T = T + 25;
    dl = hyp - anchor;
    if norm(dl) <= 5, T = T + 25; return; end
    brg = mod(atan2d(dl(2), dl(1)) + err, 360);
    P = cutSector(P, anchor, brg, epsdeg, pad);
    if size(P,1) < 3, T = T + 2*bound + 100; return; end
    C = mecCircle(P, pad);
    if norm(anchor - C(1:2)) + C(3) <= Rclr, T = T + 25; return; end
    if C(3) <= Rclr, T = T + norm(anchor - C(1:2)) + 25; return; end
    [tgt, nb] = halfStep(anchor, brg, bound, epsdeg, pad);
    T = T + norm(anchor - tgt);
    if nb <= Rclr, T = T + 25; return; end
    anchor = tgt; bound = nb;
end
T = T + 2*bound + 100;
end

function q = adaptiveSecondPoint(obs, cur, PRM, negPos)
[P, C] = localize(obs, PRM.eps, PRM.sides, PRM.pad, negPos, PRM.R0, PRM.RHO_MAX, PRM.RHO_MIN);
first = obs(1,:); u = [cosd(first(3)) sind(first(3))];
rlim = PRM.RHO_MIN - 0.1; minBase = 20;
old = secondPtCand(first, PRM.fwd, PRM.side);
oldc = [old(1,:); old(2,:)];
safe = false(size(oldc,1),1);
for i = 1:size(oldc,1)
    safe(i) = all(sqrt(sum((obs(:,1:2) - oldc(i,:)).^2, 2)) >= minBase) && ...
              (max(sqrt(sum((P - oldc(i,:)).^2, 2))) <= rlim);
end
fallback = oldc(safe,:);
cand = cur; cand(end+1,:) = C(1:2);
cc = C(1:2); cr = C(3);
sr = rlim - cr - PRM.pad;
if sr > 0
    off = cur - cc; dd = norm(off);
    if dd > 0, cand(end+1,:) = cc + off*min(1, sr/dd); end
    for i = 0:23, cand(end+1,:) = cc + sr*[cosd(i*15) sind(i*15)]; end
    angs = [0:15:345, atan2d(off(2), off(1))];
    for a = angs
        ray = [cosd(a) sind(a)]; al = rlim*2;
        for i = 1:size(P,1)
            rel = cc - P(i,:); pr = rel*ray';
            disc = pr^2 + rlim^2 - rel*rel';
            if disc < 0, al = 0; break; end
            al = min(al, -pr + sqrt(disc));
        end
        al = max(0, al - PRM.pad);
        cand(end+1,:) = cc + al*ray; cand(end+1,:) = cc + (al/2)*ray;
    end
end
pn = min(P*(u'), [], 1); pf = max(P*(u'), [], 1);
nv = P(find(P*u' == pn, 1), :); fv = P(find(P*u' == pf, 1), :);
hyp = [cc; cc + 0.55*(nv - cc); cc + 0.55*(fv - cc)];
er = PRM.eps*pi/180; sn = sin(er); csn = cos(er);
feas = zeros(0,2); best = inf; q = []; %#ok<NASGU>
for i = 1:size(cand,1)
    x = cand(i,:);
    if ~all(isfinite(x)) || ~all(sqrt(sum((obs(:,1:2) - x).^2, 2)) >= minBase), continue; end
    if max(sqrt(sum((P - x).^2, 2))) > rlim, continue; end
    feas(end+1,:) = x; %#ok<AGROW>
    rr = zeros(1,size(hyp,1));
    for h = 1:size(hyp,1)
        r1 = hyp(h,:) - first(1:2); r2 = hyp(h,:) - x;
        d1 = norm(r1); d2 = norm(r2);
        if d2 <= 5, rr(h) = 0; continue; end
        den = d1*d2;
        csint = 0; if den > 1e-9, csint = abs(r1(1)*r2(2) - r1(2)*r2(1))/den; end
        rr(h) = min(cr, sn*(d1 + d2)/max(csint, 0.02));
    end
    shape = 1.2*mean(rr) + 0.3*max(rr);
    rel = x - first(1:2);
    tr = abs(u(1)*rel(2) - u(2)*rel(1)); lo = abs(u*rel');
    base = 1.2*max(0, 120 - max(0, tr*csn - lo*sn));
    tot = norm(cur - x) + norm(x - cc) + shape + base;
    if tot < best, best = tot; q = x; end
end
if isempty(q)
    if ~isempty(fallback)
        dd = sqrt(sum((fallback - cur).^2, 2)); [~, k] = min(dd); q = fallback(k,:);
    else
        error('q3:geo','没有通过接收范围与基线检查的第二检测点');
    end
end
end

% =====================================================================
%  认证清除与顺路选点
% =====================================================================
function q = chooseClearPoint(P, cc, cur, fb, fol, R)
q = fb;
if size(P,1) < 3, return; end
if max(sqrt(sum((P - fb).^2, 2))) > R, return; end
if max(sqrt(sum((P - cur).^2, 2))) <= R, q = cur; return; end
rad = R - 1e-4;
cand = fb; cand(end+1,:) = cc;
if ~isempty(fol)
    cand(end+1,:) = fol;
    disp = fol - cur; Lg = norm(disp);
    if Lg > 1e-9
        ray = disp/Lg; lo = 0; hi = Lg; ok = true;
        for i = 1:size(P,1)
            rel = cur - P(i,:); pr = rel*ray';
            disc = pr^2 + rad^2 - rel*rel';
            if disc < 0, ok = false; break; end
            rt = sqrt(disc); lo = max(lo, -pr - rt); hi = min(hi, -pr + rt);
        end
        if ok && lo <= hi
            x = cur + ((lo + min(hi, lo + 1e-4))/2)*ray;
            if max(sqrt(sum((P - x).^2, 2))) <= R, q = x; return; end
        end
    end
end
for i = 1:size(P,1)
    for d = [1 2]
        if d == 1, dd = cur; else, dd = fol; end
        if isempty(dd), continue; end
        off = dd - P(i,:); l = norm(off);
        if l > 1e-9, cand(end+1,:) = P(i,:) + off*(rad/l); end
    end
end
for i = 1:size(P,1)-1
    for j = i+1:size(P,1)
        off = P(j,:) - P(i,:); sep = norm(off);
        if sep <= 1e-9 || sep > 2*rad, continue; end
        mid = (P(i,:) + P(j,:))/2; acr = [-off(2) off(1)]/sep;
        hw = sqrt(max(0, rad^2 - sep^2/4));
        cand(end+1,:) = mid + hw*acr; cand(end+1,:) = mid - hw*acr;
    end
end
angs = [0:15:345, atan2d(cur(2)-cc(2), cur(1)-cc(1))];
if ~isempty(fol), angs(end+1) = atan2d(fol(2)-cc(2), fol(1)-cc(1)); end
for a = angs
    ray = [cosd(a) sind(a)]; al = 2*rad;
    for i = 1:size(P,1)
        rel = cc - P(i,:); pr = rel*ray';
        disc = pr^2 + rad^2 - rel*rel';
        if disc < 0, al = -1; break; end
        al = min(al, -pr + sqrt(disc));
    end
    if al > 0, cand(end+1,:) = cc + max(0, al - 1e-5)*ray; end
end
bl = [inf inf inf inf];
for i = 1:size(cand,1)
    x = cand(i,:);
    if max(sqrt(sum((P - x).^2, 2))) > R, continue; end
    in = norm(cur - x); out = 0;
    if ~isempty(fol), out = norm(x - fol); end
    key = [in + out, in, x(1), x(2)];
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

% =====================================================================
%  开放路线规划
% =====================================================================
function ord = openRoute(start, names, pts)
n = size(pts,1);
if n == 0, ord = {}; return; end
if n == 1, ord = names; return; end
node = [pts; start; start];
D = zeros(n+2);
for i = 1:n+2
    for j = 1:n+2
        if i > n && j > n, continue; end
        if i == n+2 || j == n+2
            D(i,j) = 0;
        else
            D(i,j) = norm(node(i,:) - node(j,:));
        end
    end
end
if n <= 11
    idx = exactRoute(D, n);
else
    idx = heuristicRoute(D, n);
end
ord = names(idx);
end

function route = exactRoute(D, n)
M = 2^n; full = M-1;
C = inf(M,n); PAR = zeros(M,n);
for j = 1:n, C(2^(j-1), j) = D(n+1, j); end
for mask = 1:full
    for last = 1:n
        if bitand(mask, 2^(last-1)) == 0, continue; end
        cur = C(mask,last);
        if ~isfinite(cur), continue; end
        rem = bitxor(full, mask);
        for nxt = 1:n
            if bitand(rem, 2^(nxt-1)) == 0, continue; end
            nm = mask + 2^(nxt-1); cand = cur + D(last, nxt);
            if cand < C(nm,nxt) - 1e-9, C(nm,nxt) = cand; PAR(nm,nxt) = last; end
        end
    end
end
bc = inf; last = 1;
for j = 1:n
    c = C(full,j) + D(j, n+2);
    if c < bc - 1e-9, bc = c; last = j; end
end
route = zeros(1,n); mask = full; k = n; cur = last;
while cur > 0 && k >= 1
    route(k) = cur; p = PAR(mask,cur);
    mask = mask - 2^(cur-1); cur = p; k = k - 1;
end
end

function route = heuristicRoute(D, n)
S = n+1; E = n+2;
bestR = []; bestC = inf;
dStart = D(S, 1:n);
[~, firsts] = sort(dStart);
for first = firsts
    rest = setdiff(1:n, first); route = first;
    while ~isempty(rest)
        [~, k] = min(D(route(end), rest)); route(end+1) = rest(k); rest(k) = []; %#ok<AGROW>
    end
    c0 = pathCost(D, route, S, E);
    if c0 < bestC - 1e-9, bestR = route; bestC = c0; end
    r2 = improveRoute(route, D, n); c2 = pathCost(D, r2, S, E);
    if c2 < bestC - 1e-9, bestR = r2; bestC = c2; end
end
route = bestR;
end

function c = pathCost(D, route, S, E)
c = D(S, route(1));
for i = 1:numel(route)-1, c = c + D(route(i), route(i+1)); end
c = c + D(route(end), E);
end

function route = improveRoute(route, D, n)
S = n+1; E = n+2;
for it = 1:100
    bd = -1e-9; mv = 0; bi = 0; bj = 0;
    for L = 1:n-1
        before = S; if L > 1, before = route(L-1); end
        for R = L+1:n
            after = E; if R < n, after = route(R+1); end
            dl = D(before,route(R)) + D(route(L),after) - D(before,route(L)) - D(route(R),after);
            if dl < bd, bd = dl; mv = 1; bi = L; bj = R; end
        end
    end
    for sr = 1:n
        node = route(sr);
        before = S; if sr > 1, before = route(sr-1); end
        after = E;  if sr < n, after = route(sr+1); end
        rem = D(before,after) - D(before,node) - D(node,after);
        red = route([1:sr-1, sr+1:n]);
        for dst = 1:n
            if dst == sr, continue; end
            b2 = S; if dst > 1, b2 = red(dst-1); end
            a2 = E; if dst <= n-1, a2 = red(dst); end
            dl = rem + D(b2,node) + D(node,a2) - D(b2,a2);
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

% =====================================================================
%  策略状态机
% =====================================================================
function S = stNew(CL, PRM)
S.CL = CL; S.PRM = PRM;
S.OBS = cell(1,20); S.NS = cell(1,20); S.EXCL = cell(1,20);
S.DISC = false(1,20); S.CLR = false(1,20); S.SRES = zeros(20,7);
S.CLRPOS = nan(20,2); S.CLRT = nan(20,1);
S.doneSta = false(1,7); S.follow = [];
S.err = ''; S.halve = 0; S.cert = 0; S.phase = 'enter';
for c = 1:20, S.OBS{c} = zeros(0,3); S.NS{c} = zeros(0,2); end
S.chk = struct('complete',false,'cleared',0,'found',0,'missing',0,'reason','not_started');
end

function S = stErr(S, msg)
S.err = msg;
end

function n = st_found(S),   n = sum(S.DISC); end
function n = st_cleared(S), n = sum(S.CLR);  end

function [S, res, brg] = st_measure(S, ch, pos, purpose, stIdx) %#ok<INUSD>
res = ''; brg = 0;
if ~isempty(S.err), return; end
if S.CLR(ch) || ~isempty(S.EXCL{ch})
    S = stErr(S, '不能继续检测已完成或已排除的频道'); return;
end
[S.CL, res, brg] = netMeasure(S.CL, pos, ch);
if ~isempty(S.CL.err), S = stErr(S, S.CL.err); return; end
if ~isempty(stIdx)
    switch res
        case 'direction',  S.SRES(ch,stIdx) = 1;
        case 'near',       S.SRES(ch,stIdx) = 2;
        otherwise,         S.SRES(ch,stIdx) = 3;
    end
end
if strcmp(res,'direction') || strcmp(res,'near'), S.DISC(ch) = true; end
if strcmp(res,'no_signal') && ~any(sqrt(sum((S.NS{ch} - pos).^2, 2)) < 1e-5)
    S.NS{ch}(end+1,:) = pos;
end
if strcmp(res,'direction')
    if ~any(sqrt(sum((S.OBS{ch}(:,1:2) - pos).^2, 2)) < 1e-5)
        S.OBS{ch}(end+1,:) = [pos brg];
    end
end
if st_found(S) > S.PRM.MAX_SRC
    S = stErr(S, '发现频道数超过题目上限 16');
end
end

function [S, ok] = st_clear(S, ch, pos, reason) %#ok<INUSD>
ok = false;
if ~isempty(S.err), return; end
if S.CLR(ch), S = stErr(S, '不重复清除已成功清除的频道'); return; end
if ~isempty(S.OBS{ch})
    try
        [P, C] = localize(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                          S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
        adj = chooseClearPoint(P, C(1:2), S.CL.pos, pos, S.follow, S.PRM.Rclr);
        if norm(adj - pos) > 1e-5, pos = adj; end
    catch
    end
end
[S.CL, ok] = netClear(S.CL, pos, ch);
if ~isempty(S.CL.err), S = stErr(S, S.CL.err); return; end
if ok
    S.DISC(ch) = true; S.CLR(ch) = true; S.EXCL{ch} = '';
    S.CLRPOS(ch,:) = pos; S.CLRT(ch) = S.CL.vt; S.cert = S.cert + 1;
end
end

function S = st_clearNear(S, ch)
[S, ok] = st_clear(S, ch, S.CL.pos, 'near 反馈，距离不超过 5 米');
if ~ok && isempty(S.err), S = stErr(S, 'near 后原地清除仍失败，与题目规则矛盾'); end
end

function S = st_updateExclusions(S)
f = st_found(S);
for ch = 1:20
    if S.DISC(ch) || S.CLR(ch) || ~isempty(S.EXCL{ch}), continue; end
    if f == S.PRM.MAX_SRC
        S.EXCL{ch} = '16_distinct_sources_already_discovered';
    elseif all(S.SRES(ch,:) == 3)
        S.EXCL{ch} = 'all_7_guaranteed_coverage_stations_no_signal';
    end
end
end

function e = st_candCenter(S, ch)
o = S.OBS{ch};
if isempty(o), e = S.CL.pos; return; end
try
    [P, C] = localize(o, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                      S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
    if size(o,1) == 1
        A = 0; wx = 0; wy = 0;
        for k = 1:size(P,1)
            a = P(k,:); b = P(mod(k,size(P,1)) + 1,:);
            cr = a(1)*b(2) - b(1)*a(2);
            A = A + cr; wx = wx + (a(1)+b(1))*cr; wy = wy + (a(2)+b(2))*cr;
        end
        if abs(A) > 1e-8, e = [wx/(3*A) wy/(3*A)]; else, e = C(1:2); end
    else
        e = C(1:2);
    end
catch
    e = o(end,1:2);
end
end

function [S, ok] = st_tryRefinedClear(S, ch)
ok = false;
if ~isempty(S.err), return; end
try
    [~, C] = localize(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                      S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
catch
    return;
end
c = C(1:2); r = C(3);
if norm(S.CL.pos - c) + r <= S.PRM.Rclr
    tgt = S.CL.pos;
elseif r <= S.PRM.Rclr
    tgt = c;
else
    return;
end
[S, ok] = st_clear(S, ch, tgt, '新观测使包围圆缩小到可认证清除');
if ~ok && isempty(S.err), S = stErr(S, '新增观测的可靠清除失败'); end
end

function S = st_recover(S, ch, reason) %#ok<INUSD>
o = S.OBS{ch};
if isempty(o), S = stErr(S, '缺少可信方向观测，不能启动保守恢复'); return; end
anchor = o(end,1:2);
[S, res, brg] = st_measure(S, ch, anchor, 'reacquire_for_conservative_recovery', []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    S = st_halve(S, ch, anchor, brg, S.PRM.RHO_MAX);
else
    S = stErr(S, '在此前有信号的位置无法重新接收，停止检查');
end
end

function S = st_halve(S, ch, pos, brg, bound)
for step = 0:S.PRM.maxHalve
    if ~isempty(S.err), return; end
    try
        [P, ~] = localize(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                          S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
        gb = max(sqrt(sum((P - pos).^2, 2))) + S.PRM.pad;
        if gb < bound, bound = gb; end
    catch
    end
    if bound <= S.PRM.Rclr
        [S, ok] = st_clear(S, ch, pos, '距离上界满足可靠清除条件');
        if ~ok && isempty(S.err), S = stErr(S, '保守减半上界内清除仍失败'); end
        return;
    end
    if step == S.PRM.maxHalve
        S = stErr(S, '减半靠近达到有限步数上限，目标仍未完成'); return;
    end
    [tgt, nb] = halfStep(pos, brg, bound, S.PRM.eps, S.PRM.pad);
    if nb <= S.PRM.Rclr
        [S, ok] = st_clear(S, ch, tgt, '减半移动后距离上界满足可靠清除条件');
        if ~ok && isempty(S.err), S = stErr(S, '减半后的保证清除失败'); end
        return;
    end
    S.halve = S.halve + 1;
    [S, res, brg2] = st_measure(S, ch, tgt, 'half_distance_approach', []);
    if ~isempty(S.err), return; end
    if strcmp(res,'near')
        S = st_clearNear(S, ch); return;
    end
    if ~strcmp(res,'direction')
        S = stErr(S, '保证接收范围内出现 no_signal，不能继续使用该距离证明'); return;
    end
    [S, ok] = st_tryRefinedClear(S, ch);
    if ok, return; end
    pos = tgt; brg = brg2; bound = nb;
end
end

function S = st_resolve(S, ch)
if S.CLR(ch), return; end
if size(S.OBS{ch},1) < 2, S = stErr(S, '本分支要求至少两处方向观测'); return; end
try
    [P, C] = localize(S.OBS{ch}, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                      S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
catch
    S = st_recover(S, ch, '交会区域几何异常'); return;
end
cur = S.CL.pos; cc = C(1:2); cr = C(3);
if norm(cur - cc) + cr <= S.PRM.Rclr
    [S, ok] = st_clear(S, ch, cur, '当前位置已能包住全部可能位置');
    if ~ok && isempty(S.err), S = st_recover(S, ch, '几何保证清除返回未发现'); end
    return;
end
if cr <= S.PRM.Rclr
    [S, ok] = st_clear(S, ch, cc, '包围圆半径已足够小');
    if ~ok && isempty(S.err), S = st_recover(S, ch, '包围圆中心清除返回未发现'); end
    return;
end
if cr < S.PRM.RHO_MIN - S.PRM.pad
    [anc, bnd] = refineAnchor(P, cc, cr, cur, S.PRM.eps, S.PRM.pad, S.PRM.Rclr, S.PRM.RHO_MIN);
else
    o1 = S.OBS{ch}(1,:);
    anc = o1(1:2) + (S.PRM.RHO_MAX/2)*[cosd(o1(3)) sind(o1(3))];
    bnd = contractionFactor(S.PRM.eps)*S.PRM.RHO_MAX + S.PRM.pad;
end
[S, res, brg] = st_measure(S, ch, anc, 'bearing_before_half_distance', []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    [S, ok] = st_tryRefinedClear(S, ch);
    if ~ok && isempty(S.err), S = st_halve(S, ch, anc, brg, bnd); end
else
    S = st_recover(S, ch, '安全包围位置未收到信号');
end
end

function S = st_resolveTarget(S, ch)
if ~isempty(S.err), return; end
if size(S.OBS{ch},1) == 1
    [S, ok] = st_tryRefinedClear(S, ch);
    if ok, return; end
end
if size(S.OBS{ch},1) >= 2, S = st_resolve(S, ch); return; end
if isempty(S.OBS{ch}), S = stErr(S, '目标缺少方向观测，不能安排补测'); return; end
try
    sec = adaptiveSecondPoint(S.OBS{ch}, S.CL.pos, S.PRM, S.NS{ch});
catch
    S = st_recover(S, ch, '第二检测点几何异常'); return;
end
[S, res] = st_measure(S, ch, sec, 'question2_second_point', []);
if ~isempty(S.err), return; end
if strcmp(res,'near')
    S = st_clearNear(S, ch);
elseif strcmp(res,'direction')
    S = st_resolve(S, ch);
else
    S = st_recover(S, ch, '保证接收的第二点未收到信号');
end
end

function S = st_scanStation(S, idx)
order = [S.CL.ch, setdiff(1:20, S.CL.ch)];
for ch = order
    if ~isempty(S.err), return; end
    if S.CLR(ch) || ~isempty(S.EXCL{ch}) || size(S.OBS{ch},1) >= 2, continue; end
    [S, res] = st_measure(S, ch, S.PRM.STA(idx,:), 'base_station_scan', idx);
    if ~isempty(S.err), return; end
    if strcmp(res,'near'), S = st_clearNear(S, ch); end
    S = st_updateExclusions(S);
end
end

function S = st_opportunistic(S)
cur = S.CL.pos;
order = [S.CL.ch, setdiff(1:20, S.CL.ch)];
for ch = order
    if ~isempty(S.err), return; end
    if S.CLR(ch) || isempty(S.OBS{ch}), continue; end
    o = S.OBS{ch};
    if any(sqrt(sum((o(:,1:2) - cur).^2, 2)) < 150), continue; end
    if ~isempty(S.NS{ch}) && any(sqrt(sum((S.NS{ch} - cur).^2, 2)) <= 1e-5), continue; end
    try
        [~, C] = localize(o, S.PRM.eps, S.PRM.sides, S.PRM.pad, S.NS{ch}, ...
                          S.PRM.R0, S.PRM.RHO_MAX, S.PRM.RHO_MIN);
    catch
        continue;
    end
    cc = C(1:2); cr = C(3);
    if size(o,1) == 1
        if norm(cur - st_candCenter(S, ch)) >= S.PRM.oppR, continue; end
    else
        if cr <= S.PRM.Rclr, continue; end
        if norm(cur - cc) + cr >= S.PRM.RHO_MIN - 0.1, continue; end
        lb = 0;
        for k = 1:size(o,1)
            u = [cosd(o(k,3)) sind(o(k,3))];
            lb = max(lb, abs(u(1)*(cur(2)-o(k,2)) - u(2)*(cur(1)-o(k,1))));
        end
        if lb < 150, continue; end
    end
    [S, res] = st_measure(S, ch, cur, 'opportunistic_additional_observation', []);
    if ~isempty(S.err), return; end
    if strcmp(res,'near'), S = st_clearNear(S, ch); end
    S = st_updateExclusions(S);
end
end

function chk = st_completion(S)
found = st_found(S); cleared = sum(S.CLR); miss = 0;
for ch = 1:20
    if S.CLR(ch), continue; end
    byCnt = (found == S.PRM.MAX_SRC) && ~S.DISC(ch);
    byCov = ~S.DISC(ch) && all(S.SRES(ch,:) == 3);
    if byCnt || byCov, continue; end
    miss = miss + 1;
end
cntOK = (cleared >= S.PRM.MIN_SRC) && (cleared <= S.PRM.MAX_SRC);
chk.complete = (miss == 0) && cntOK;
chk.found = found; chk.cleared = cleared; chk.missing = miss; chk.cntOK = cntOK;
if miss > 0
    chk.reason = 'unfinished_channels';
elseif ~cntOK
    chk.reason = 'source_count_inconsistent';
elseif cleared == S.PRM.MAX_SRC
    chk.reason = '16_sources_cleared';
else
    chk.reason = 'all_channels_cleared_or_excluded';
end
end

function S = st_run(S)
S = st_scanStation(S, 1);
S.doneSta(1) = true;
guard = 0;
while true
    if ~isempty(S.err), break; end
    guard = guard + 1; if guard > 400, S = stErr(S, '主循环超过 400 轮'); break; end
    S = st_updateExclusions(S);
    if ~any(~S.DISC & cellfun(@isempty, S.EXCL)), S.doneSta(:) = true; end
    names = {}; pts = zeros(0,2);
    for i = 1:7
        if ~S.doneSta(i)
            names{end+1} = sprintf('S%d', i-1); pts(end+1,:) = S.PRM.STA(i,:); %#ok<AGROW>
        end
    end
    for ch = 1:20
        if S.DISC(ch) && ~S.CLR(ch)
            names{end+1} = sprintf('C%d', ch); pts(end+1,:) = st_candCenter(S, ch); %#ok<AGROW>
        end
    end
    if isempty(names), break; end
    ord = openRoute(S.CL.pos, names, pts);
    if numel(ord) > 1, S.follow = pts(strcmp(names, ord{2}),:); else, S.follow = []; end
    sel = ord{1};
    if sel(1) == 'S'
        idx = str2double(sel(2:end)) + 1;
        S = st_scanStation(S, idx); S.doneSta(idx) = true;
    else
        S = st_resolveTarget(S, str2double(sel(2:end)));
        if isempty(S.err), S = st_opportunistic(S); end
    end
end
S.phase = 'completion_verification';
S = st_updateExclusions(S);
S.chk = st_completion(S);
end

% =====================================================================
%  绘图（在线版：不画真值源；画清除位置 + 认证包围圆）
% =====================================================================
function plotQ3Online(S, PRM, g)
CL = S.CL; L = CL.log; R0 = PRM.R0;
C.region = [0.18 0.21 0.30]; C.cov = [0.36 0.60 0.92]; C.sta = [0.45 0.47 0.55];
C.path = [0.13 0.14 0.18];  C.scan = [0.20 0.42 0.86]; C.ok = [0.13 0.63 0.36];
C.bad = [0.83 0.20 0.24];   C.cert = [0.55 0.36 0.85]; C.track = [0.95 0.60 0.09];
h.fig = figure('Color','w','Units','pixels','Position',[60 40 1220 770], ...
    'Name', sprintf('问题三 在线对战 | 第 %d 局', g), 'NumberTitle','off','Renderer','painters');
h.ax = axes('Parent',h.fig,'Position',[0.055 0.080 0.700 0.855]); hold(h.ax,'on');
set(h.ax,'Color',[0.988 0.990 0.995],'Box','on','LineWidth',0.9,'FontSize',10,'Layer','top', ...
    'XColor',[0.35 0.35 0.38],'YColor',[0.35 0.35 0.38]);
th = linspace(0,2*pi,721);
for i = 1:7
    drawDiskClip(h.ax, PRM.STA(i,1), PRM.STA(i,2), PRM.RHO_MIN, R0, C.cov, 0.09);
end
hL.reg = plot(h.ax, R0*cos(th), R0*sin(th), '--','Color',C.region,'LineWidth',1.3);
hL.cov = plot(h.ax, NaN, NaN, 's','MarkerSize',10,'MarkerFaceColor',C.cov,'MarkerEdgeColor','none');
hL.sta = plot(h.ax, PRM.STA(:,1), PRM.STA(:,2), '^','MarkerSize',9,'LineWidth',1.4, ...
              'MarkerEdgeColor',C.sta,'MarkerFaceColor',[1 1 1]);
try
    patch('Parent',h.ax,'XData',[L.x; NaN],'YData',[L.y; NaN],'CData',[L.t; NaN], ...
          'FaceColor','none','EdgeColor','interp','LineWidth',2.3);
catch
    plot(h.ax, L.x, L.y, '-','Color',C.path,'LineWidth',2.0);
end
try, scatter(h.ax, L.x, L.y, 16, L.t, 'filled','MarkerFaceAlpha',0.45); catch, end
iS = L.ev == 1; iOK = L.ev == 2; iBad = L.ev == 3;
hL.scan = plot(h.ax, L.x(iS), L.y(iS), 'o','MarkerSize',5,'LineWidth',1.0, ...
               'MarkerEdgeColor',C.scan,'MarkerFaceColor',[1 1 1]);
hL.ok   = plot(h.ax, L.x(iOK), L.y(iOK), 'p','MarkerSize',10,'LineWidth',1.0, ...
               'MarkerEdgeColor',C.ok*0.65,'MarkerFaceColor',C.ok);
plot(h.ax, L.x(iBad), L.y(iBad), 'x','MarkerSize',7,'LineWidth',1.3,'Color',C.bad);
for ch = 1:20
    if ~S.CLR(ch) || any(isnan(S.CLRPOS(ch,:))), continue; end
    p = S.CLRPOS(ch,:);
    plot(h.ax, p(1), p(2), 'p','MarkerSize',17,'MarkerFaceColor',C.ok, ...
         'MarkerEdgeColor',[1 1 1],'LineWidth',1.5);
    plot(h.ax, p(1), p(2), 'p','MarkerSize',17,'MarkerEdgeColor',C.ok*0.55,'LineWidth',1.0);
    drawDiskClip(h.ax, p(1), p(2), PRM.CLEAR_R, R0, C.ok, 0.16, C.ok*0.85);
    try
        [~, CC] = localize(S.OBS{ch}, PRM.eps, PRM.sides, PRM.pad, S.NS{ch}, ...
                           PRM.R0, PRM.RHO_MAX, PRM.RHO_MIN);
        tt = linspace(0,2*pi,181);
        plot(h.ax, CC(1)+CC(3)*cos(tt), CC(2)+CC(3)*sin(tt), '--','Color',C.cert,'LineWidth',1.4);
    catch
    end
    text(h.ax, p(1)+30, p(2)+30, sprintf('ch%d', ch), 'FontSize',9, ...
         'Color',C.ok*0.6,'FontWeight','bold');
end
for ch = 1:20
    if S.CLR(ch) || isempty(S.OBS{ch}), continue; end
    try
        [~, CC] = localize(S.OBS{ch}, PRM.eps, PRM.sides, PRM.pad, S.NS{ch}, ...
                           PRM.R0, PRM.RHO_MAX, PRM.RHO_MIN);
        tt = linspace(0,2*pi,181);
        plot(h.ax, CC(1)+CC(3)*cos(tt), CC(2)+CC(3)*sin(tt), '-','Color',C.track,'LineWidth',1.1);
    catch
    end
end
plot(h.ax, 0, 0, 'o','MarkerSize',12,'LineWidth',2.2,'MarkerEdgeColor',[0.15 0.16 0.20], ...
     'MarkerFaceColor',[1.00 0.93 0.55]);
text(h.ax, 70, 70, '起点 O','FontSize',10.5,'FontWeight','bold','Color',[0.25 0.25 0.30]);
xb = 1150; yb = -1700;
plot(h.ax,[xb xb+500],[yb yb],'-','Color',[0.35 0.35 0.40],'LineWidth',3);
text(h.ax, xb+250, yb+95, '500 m','HorizontalAlignment','center','FontSize',9.5,'Color',[0.35 0.35 0.40]);
axis(h.ax,'equal'); LL = R0 + 250;
xlim(h.ax,[-LL LL]); ylim(h.ax,[-LL LL]);
set(h.ax,'XTick',-1800:600:1800,'YTick',-1800:600:1800);
grid(h.ax,'on'); set(h.ax,'GridAlpha',0.10,'GridColor',[0.45 0.45 0.50]);
xlabel(h.ax,'x (m)'); ylabel(h.ax,'y (m)');
ttl = sprintf(['问题三 在线对战   |   清除 %d 个频道，排除 %d 个   |   虚拟用时 %.0f s，%.1f s/源'], ...
    S.chk.cleared, sum(~cellfun(@isempty, S.EXCL)), CL.vt, CL.vt/max(S.chk.cleared,1));
title(h.ax, ttl, 'FontSize',11.5,'FontWeight','bold','Color',[0.13 0.14 0.18]);
hDum1 = plot(h.ax, NaN, NaN, '-','Color',[0.30 0.55 0.78],'LineWidth',2.3);
hDum2 = plot(h.ax, NaN, NaN, 'p','MarkerSize',13,'MarkerFaceColor',C.ok,'MarkerEdgeColor',C.ok*0.55);
hDum3 = plot(h.ax, NaN, NaN, '--','Color',C.cert,'LineWidth',1.4);
hL.leg = legend(h.ax, [hL.reg hL.cov hL.sta hDum1 hL.scan hL.ok hDum2 hDum3], ...
    {sprintf('目标区 R_0=%.0f m', R0), ...
     sprintf('7 个基础站保底接收盘（ρmin=%.0f m，已裁剪）', PRM.RHO_MIN), ...
     '基础检测站 S0…S6', '实际行走轨迹（按时间着色）', '测向 /measure', '清除成功 /clear', ...
     '已清除频道（含 20 m 清除盘）', '认证包围圆（定位不确定范围）'}, ...
    'Location','northwest','Box','off','FontSize',9,'TextColor',[0.20 0.20 0.24]);
Tmax = max(max(L.t),1);
caxis(h.ax,[0 Tmax]);   % ★ 修改：clim -> caxis（兼容旧版 MATLAB）
h.cb = colorbar(h.ax);
set(h.cb,'Position',[0.788 0.140 0.020 0.740],'FontSize',9.5,'Color',[0.30 0.30 0.34]);
ylabel(h.cb,'已用虚拟时间 t (s)','FontSize',10);
set(h.ax,'Position',[0.055 0.080 0.700 0.855]);
ex = sum(~cellfun(@isempty, S.EXCL));
panel = { ...
    '\bf运行结果（在线）\rm', ...
    sprintf('成功清除   %d 个频道', S.chk.cleared), ...
    sprintf('发现频道   %d', S.chk.found), ...
    sprintf('未完成     %d', S.chk.missing), ...
    sprintf('虚拟总用时 %.0f s', CL.vt), ...
    sprintf('平均用时   %.1f s/源', CL.vt/max(S.chk.cleared,1)), ...
    sprintf('行走里程   %.0f m', CL.moved), ...
    sprintf('检测次数   %d', CL.nMeas), ...
    sprintf('换频次数   %d', CL.nSw), ...
    sprintf('认证清除   %d 次', S.cert), ...
    sprintf('减半步数   %d', S.halve), ...
    sprintf('排除频道   %d', ex), ...
    sprintf('站点到达   %d / 7', sum(S.doneSta)), ...
    sprintf('接口请求   %d 次（重试 %d）', CL.requests, CL.retries), ...
    ' ', ...
    '\bf完成性核验\rm', ...
    sprintf('结果       %s', S.chk.reason), ...
    sprintf('通过       %d', double(S.chk.complete)), ...
    ' ', ...
    '真值源数不通过接口返回，', ...
    '仅演练测试界面可查', ...
    ' ', ...
    sprintf('绘制于 %s', char(datetime('now','Format','yyyy-MM-dd HH:mm')))};
annotation(h.fig,'textbox',[0.828 0.10 0.162 0.79],'String',panel,'FontSize',9.4, ...
    'Color',[0.20 0.21 0.25],'Interpreter','tex','EdgeColor',[0.86 0.88 0.92], ...
    'LineWidth',1.0,'BackgroundColor',[0.976 0.981 0.992],'VerticalAlignment','top');
idx = find(L.ev == 2, 1, 'last');
if ~isempty(idx)
    try
        h.ax2 = axes('Parent',h.fig,'Position',[0.075 0.115 0.175 0.175]);
        copyobj(get(h.ax,'Children'), h.ax2);
        colormap(h.ax2, parula(256));
        caxis(h.ax2,[0 Tmax]);   % ★ 修改：clim -> caxis（兼容旧版 MATLAB）
        set(h.ax2,'Box','on','LineWidth',0.8,'FontSize',8.5,'Color','w','Layer','top','XTick',[],'YTick',[]);
        axis(h.ax2,'equal');
        set(h.ax2,'XLim',[L.x(idx)-80 L.x(idx)+80],'YLim',[L.y(idx)-80 L.y(idx)+80]);
        grid(h.ax2,'on'); title(h.ax2,'清除动作放大（20 m 圆盘）','FontSize',9,'FontWeight','normal');
    catch
    end
end
if PRM.saveFig
    if ~exist(PRM.figDir,'dir'), mkdir(PRM.figDir); end
    nm = fullfile(PRM.figDir, sprintf('q3_online_game%02d.png', g));
    set(h.fig,'PaperPositionMode','auto');
    print(h.fig,'-dpng','-r200',nm);
    fprintf('   图已保存：%s\n', nm);
end
end

function drawDiskClip(ax, cx, cy, r, R0, col, alpha, edgeCol)
if nargin < 8 || isempty(edgeCol), edgeCol = 'none'; end
D = hypot(cx, cy);
if D < 1e-12
    rr = min(r, R0); t = linspace(0, 2*pi, 181);
    patch('Parent',ax,'XData',rr*cos(t),'YData',rr*sin(t),'FaceColor',col, ...
          'FaceAlpha',alpha,'EdgeColor',edgeCol); return;
end
if D + r <= R0 + 1e-9
    t = linspace(0, 2*pi, 181);
    patch('Parent',ax,'XData',cx + r*cos(t),'YData',cy + r*sin(t),'FaceColor',col, ...
          'FaceAlpha',alpha,'EdgeColor',edgeCol); return;
end
if D >= R0 + r, return; end
th0 = atan2(cy, cx);
bR  = acos(max(min((D^2 + R0^2 - r^2 )/(2*D*R0), 1), -1));
ph  = acos(max(min((D^2 + r^2  - R0^2)/(2*D*r ), 1), -1));
t1  = linspace(th0 - bR, th0 + bR, 181);
t2  = linspace(th0 + pi - ph, th0 + pi + ph, 181);
patch('Parent',ax,'XData',[R0*cos(t1), cx + r*cos(t2)],'YData',[R0*sin(t1), cy + r*sin(t2)], ...
      'FaceColor',col,'FaceAlpha',alpha,'EdgeColor',edgeCol);
end

% =====================================================================
%  小工具
% =====================================================================
function s = gdef(s0, name, def)
if isstruct(s0) && isfield(s0, name) && ~isempty(s0.(name))
    s = s0.(name);
else
    s = def;
end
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