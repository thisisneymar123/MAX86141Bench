// Reuse the established fake SPI/clock and assertion utilities, not a second
// implementation of the acquisition path under test.
#define main bounded_acquisition_fixture_main
#include "acq_runner_boundary.cpp"
#undef main

int main(int argc, char **argv) {
    require(argc >= 2,"case required");
    const std::string name=argv[1];
    const int arg=argc>2?atoi(argv[2]):0;
    const bool telemetry = name == "temperature" && arg != 0;
    Max86141Runner runner; CaptureOutput out; seed(runner);
    FullAcquisitionParameters p;
    uint8_t mode=4;
    uint16_t seconds=2;
    if (name=="invalid") {
        if (arg==0) mode=5;
        else if (arg==1) seconds=0;
        else if (arg==2) seconds=61;
        else if (arg==3) p.data[14]=0x80;
        else if (arg==4) p.data[9]=19;
        else if (arg==5) p.data[12]=4;
        else if (arg==6) {p.data[9]=3; p.data[14]|=16; p.data[10]=7;}
        else p.data[0]=4;
        require(!runner.startFullAcquisition(mode,seconds,p,out),"invalid full accepted");
        require(fakeSpi.writes.empty(),"invalid full touched hardware"); return 0;
    }
    if (name=="config") {
        mode=arg%5;
        for (uint8_t i=0;i<3;++i) {p.data[i]=(arg+i)%4;p.data[3+i]=255-i*100;}
        p.data[6]=arg%4; p.data[7]=(arg+1)%4; p.data[8]=(arg+2)%4;
        p.data[11]=(arg+3)%4;
        const uint8_t bias[]={1,5,6,7};p.data[12]=bias[arg%4];p.data[13]=bias[(arg+1)%4];
        p.data[14]=arg%8; // ALC/offset/FDM, LP explicitly off.
    }
    if (name=="slow" || name=="timeout") {p.data[9]=10;p.data[10]=7;seconds=1;}
    if (name=="average") {p.data[9]=12;p.data[10]=2;}
    if (name=="dual") {p.data[9]=6;p.data[10]=3;p.data[14]|=2;}
    if (name=="burst") {p.data[9]=3;p.data[10]=1;p.data[14]|=16;}
    if (name=="quiet" || name=="prefix") mode=arg%5;
    if (name=="probe") runner.probePassed_=false;
    if (name=="safety_start") runner.setSafetyCheck(unhealthy);
    if (name=="busy") runner.streaming_=true;
    if (name=="probe" || name=="safety_start" || name=="busy") {
        require(!runner.startFullAcquisition(mode,seconds,p,out),"full gate missing");return 0;
    }
    if (name=="corrupt" || name=="late_corrupt") {
        fakeSpi.corruptRegister=arg;
        if (arg==2 || arg==10) fakeSpi.corruptMask=2;
        if (name=="late_corrupt") fakeSpi.corruptAfterReads=arg==13?2:1;
        require(!runner.startFullAcquisition(mode,seconds,p,out),"full corrupt readback accepted");
        stopped(runner);
        require(out.text.find("FULL_CONFIG")==std::string::npos,"claimed full verified on mismatch");return 0;
    }
    if (name=="metadata_capacity" || name=="metadata_short") {
        out.reject=name=="metadata_capacity";out.shortWrite=name=="metadata_short";
        require(!runner.startFullAcquisition(mode,seconds,p,out),"full metadata failure accepted");
        stopped(runner);return 0;
    }
    if (name=="baseline") {
        fakeSpi.registers[0]=arg;
        require(!runner.startFullAcquisition(mode,seconds,p,out),"full baseline alarm lost");
        stopped(runner);return 0;
    }
    require(runner.startFullAcquisition(mode,seconds,p,out,telemetry),"full start rejected");
    require(out.text.find("elapsed_ms,")==std::string::npos,"full header before synchronization");
    const FullAcquisitionParameters applied=p.applied(mode);
    char hex[33];applied.toHex(hex);
    require(out.text.find(std::string("FULL_CONFIG data=")+hex+"\n")!=std::string::npos,"wrong applied full payload");
    const uint8_t regs[]={2,3,9,10,13,16,17,18,19,21,32,33,34,35,36,37,38,39,40,41,42,43};
    size_t previous=out.text.find("FULL_CONFIG verified=yes\n");
    require(previous!=std::string::npos,"verified marker absent");
    char line[80];
    for (uint8_t address:regs) {
        require(fakeSpi.registers[address]==applied.expectedRegister(address,mode),"wrong full applied register");
        require(fakeSpi.reads[address]>=2,"full register missing fresh readback");
        snprintf(line,sizeof(line),"FULL_REG addr=0x%02X value=0x%02X\n",address,fakeSpi.registers[address]);
        const size_t pos=out.text.find(line);require(pos!=std::string::npos && pos>previous,"full register order");previous=pos;
    }
    require(out.maxWrite<=63,"full metadata >63 bytes");
    if (name=="stop") {require(runner.stop(out),"full stop failed");stopped(runner);return 0;}
    if (name=="legacy") {
        require(runner.stop(out),"full stop failed");out.text.clear();out.capacity=4096;
        require(runner.startWearStream(2,out),"legacy after full failed");
        require(!runner.fullMode_ && fakeSpi.registers[0x12]==0 && fakeSpi.registers[0x2A]==0,"full leaked to legacy");return 0;
    }
    if (name=="restart") {
        fakeMillis+=250;runner.pollStream(out);
        require(runner.fullSync_.pending(),"fixture did not enter full sync");
        require(runner.stop(out),"sync-phase STOP failed");
        fakeMillis+=1000;out.text.clear();
        require(runner.startFullAcquisition(mode,seconds,p,out),"fresh full restart rejected");
        fakeMillis+=10;runner.pollStream(out);
        require(runner.streaming() && runner.streamSettling_,"stale full sync bypassed settling or timed out restart");
        require(!runner.diagnosticAcquisitionStarted_ && out.text.find("FULL_SYNC")==std::string::npos,
                "restart emitted stale sync during settling");
        fakeMillis=runner.streamStart_+250;runner.pollStream(out);
        addFrame(mode);fakeMillis+=10;runner.pollStream(out);
        require(runner.streaming() && runner.diagnosticAcquisitionStarted_,"restart could not synchronize fresh frame");
        return 0;
    }
    fakeMillis+=250;runner.pollStream(out);
    require(!runner.diagnosticAcquisitionStarted_,"clock began before full synchronization");
    if (name=="timeout") {
        fakeMillis=runner.fullSyncStart_+p.syncTimeoutMs()-1;runner.pollStream(out);
        require(runner.streaming(),"full sync timed out early");
        ++fakeMillis;runner.pollStream(out);stopped(runner);
        require(!runner.lastSucceeded(),"full sync timeout passed");return 0;
    }
    if (name=="slow") fakeMillis+=16000;
    if (name=="prefix") {
        const uint8_t tags[]={7,2,8,3,9};
        const uint8_t n=mode==4?5:1;
        for (uint8_t i=0;i<n;++i) {
            const uint32_t word=(uint32_t(tags[i])<<19)|200;
            fakeSpi.fifo.push_back(word>>16);fakeSpi.fifo.push_back(word>>8);fakeSpi.fifo.push_back(word);
            ++fakeSpi.registers[7];
        }
    }
    addFrame(mode);fakeMillis+=10;runner.pollStream(out);resetFifo();
    require(runner.diagnosticAcquisitionStarted_,"full clock not started");
    snprintf(line,sizeof(line),"FULL_SYNC discarded=%u\n",name=="prefix"?(mode==4?5:1):0);
    require(out.text.find(line)!=std::string::npos && out.text.find("elapsed_ms,")>out.text.find(line),"full synchronization evidence/order");
    if (name == "temperature") {
        require(fakeSpi.reads[0x40] == 0, "temperature accessed before synchronization");
        const auto poll = [&](uint32_t elapsed) {
            fakeMillis = runner.acquisitionStart_ + elapsed;
            runner.pollStream(out);
        };
        out.capacity = 256;
        if (arg == 5) fakeSpi.corruptRegister = 0x40; // Stuck-low TEMP_EN readback.
        const unsigned initialAnalogReads = fakeSpi.reads[0];
        poll(10);
        if (!telemetry) {
            require(fakeSpi.reads[0x40] == 0 && out.text.find("DIE_TEMP") == std::string::npos,
                    "legacy full command enabled telemetry");
            return 0;
        }
        require(fakeSpi.registers[0x40] == 1, "one-shot not enabled");
        require(fakeSpi.reads[0] == initialAnalogReads + 2, "temperature consumed AFE status");
        if (arg == 5) {
            require(out.text.find("DIE_TEMP elapsed_ms=10 status=unavailable\n") != std::string::npos,
                    "failed one-shot arming reported a temperature");
            require(runner.streaming() && fakeSpi.temperatureBursts == 0, "arming failure affected capture");
            return 0;
        }
        require(out.text.find("DIE_TEMP") == std::string::npos, "temperature emitted before conversion");
        poll(20);
        require(fakeSpi.temperatureBursts == 0, "read unfinished temperature data");
        if (arg == 2) {
            poll(110);
            require(out.text.find("DIE_TEMP elapsed_ms=110 status=unavailable\n") != std::string::npos,
                    "stuck conversion not reported");
            require(runner.streaming() && fakeSpi.temperatureBursts == 0, "timeout stopped stream or read old data");
        } else if (arg == 4) {
            require(runner.stop(out), "stop with temperature pending failed");
            stopped(runner);
            fakeSpi.registers[0x40] = 0;
            poll(40);
            require(fakeSpi.temperatureBursts == 0 && out.text.find("DIE_TEMP") == std::string::npos,
                    "read temperature after stop");
            require(runner.startFullAcquisition(mode, seconds, p, out), "legacy restart failed");
            beginCapture(runner, out, mode);
            poll(10);
            require(out.text.find("DIE_TEMP") == std::string::npos, "pending telemetry leaked into legacy restart");
            return 0;
        } else {
            fakeSpi.registers[0x40] = 0;
            fakeSpi.registers[0x41] = 0xFF;
            fakeSpi.registers[0x42] = 0xA8;
            out.capacity = arg == 3 ? 63 : 256;
            poll(40);
            require(fakeSpi.temperatureBursts == 1, "integer and fraction were not burst-read");
            require((out.text.find("DIE_TEMP elapsed_ms=40 c16=-8\n") != std::string::npos) == (arg == 1),
                    "wrong signed fractional result or optional capacity not respected");
            require(runner.streaming() && !runner.streamStats_.acquisitionError, "optional telemetry interrupted stream");
            out.capacity = 256;
        }
        addFrame(mode);
        poll(120);
        require(runner.streamStats_.ppg1.count == 6 && runner.streamStats_.ppg2.count == 6,
                "temperature affected FIFO count");
        resetFifo();
        fakeSpi.registers[0x40] = 0;
        poll(1000);
        require(fakeSpi.registers[0x40] == 0, "temperature conversion retriggered too soon");
        poll(1010);
        require(fakeSpi.registers[0x40] == 1, "missing periodic temperature conversion");
        fakeSpi.registers[0] = INT_ALC_OVERFLOW;
        poll(1020);
        stopped(runner);
        require(!runner.lastSucceeded(), "temperature suppressed AFE fault");
        return 0;
    }
    if (name=="config" || name=="prefix") return 0;
    if (name=="poll" || name=="final") {
        fakeSpi.registers[0]=arg;
        if (name=="final") require(!runner.finishAcquisition(runner.streamStats_,out),"full final alarm accepted");
        else {fakeMillis+=10;runner.pollStream(out);}
        stopped(runner);require(!runner.lastSucceeded(),"full alarm passed");return 0;
    }
    if (name=="output") {
        addFrame(mode);out.reject=true;fakeMillis+=10;runner.pollStream(out);
        stopped(runner);require(!runner.lastSucceeded(),"full output failure passed");return 0;
    }
    if (name=="partial") {
        runner.nextChannel_=2;fakeMillis=runner.acquisitionStart_+seconds*1000;runner.pollStream(out);
        require(runner.streaming(),"pre-deadline partial frame did not receive bounded tail");
        fakeMillis=runner.acquisitionStart_+seconds*1000+p.endpointGraceMs()+1;runner.pollStream(out);
        stopped(runner);require(!runner.lastSucceeded(),"full partial frame passed");return 0;
    }
    const uint32_t frames=static_cast<uint32_t>((uint64_t(seconds)*p.rateNumerator()+p.rateDenominator()/2)/p.rateDenominator());
    for (uint32_t i=1;i<(frames?frames:1);++i) {
        addFrame(mode);fakeMillis+=10;runner.pollStream(out);resetFifo();
    }
    if (name=="end_new") {
        addFrame(mode);fakeSpi.fifo.resize(12);fakeSpi.registers[7]=4;
        fakeMillis=runner.acquisitionStart_+seconds*1000+1;runner.pollStream(out);stopped(runner);
        require(runner.lastSucceeded(),"deadline final drain emitted new partial frame");
        require(runner.streamStats_.ppg1.count==frames*3,"post-deadline new frame entered capture");return 0;
    }
    if (name=="end_pending" || name=="end_timeout") {
        addFrame(mode);fakeSpi.fifo.resize(12);fakeSpi.registers[7]=4;
        fakeMillis=runner.acquisitionStart_+seconds*1000-1;runner.pollStream(out);resetFifo();
        require(runner.nextWearWord_==4,"fixture did not leave pre-deadline partial frame");
        if (name=="end_pending") {
            addFrame(mode);fakeSpi.fifo.erase(fakeSpi.fifo.begin(),fakeSpi.fifo.begin()+12);fakeSpi.registers[7]=2;
            fakeMillis=runner.acquisitionStart_+seconds*1000+10;runner.pollStream(out);stopped(runner);
            require(runner.lastSucceeded(),"pre-deadline frame could not finish within bounded tail");
            require(runner.streamStats_.ppg1.count==(frames+1)*3,"tail frame count wrong");
        } else {
            fakeMillis=runner.acquisitionStart_+seconds*1000+p.endpointGraceMs()+1;runner.pollStream(out);stopped(runner);
            require(!runner.lastSucceeded(),"unterminated tail frame passed");
            require(std::string(runner.lastStatus()).find("endpoint timeout")!=std::string::npos,"tail timeout reason missing");
        }
        return 0;
    }
    if (name=="too_many") {addFrame(mode);addFrame(mode);addFrame(mode);fakeMillis+=10;runner.pollStream(out);resetFifo();}
    fakeMillis=runner.acquisitionStart_+seconds*1000;runner.pollStream(out);stopped(runner);
    if (name=="too_many") require(!runner.lastSucceeded(),"full upper count not enforced");
    else require(runner.lastSucceeded(),out.text.c_str());
    return 0;
}
