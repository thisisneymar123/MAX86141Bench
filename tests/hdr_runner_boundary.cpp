// Exercise the real runner/driver with the established SPI and clock fixture.
#define main bounded_acquisition_fixture_main
#include "acq_runner_boundary.cpp"
#undef main

static const uint8_t hdrTags[] = {1,7,2,8,3,9,4,10,5,11,6,12};

static void hdrWords(uint8_t first = 0, uint8_t count = 12) {
    for (uint8_t i=first; i<first+count; ++i) {
        const uint32_t word=(uint32_t(hdrTags[i])<<19)|(100+i);
        fakeSpi.fifo.push_back(word>>16); fakeSpi.fifo.push_back(word>>8); fakeSpi.fifo.push_back(word);
        ++fakeSpi.registers[7];
    }
}

int main(int argc, char **argv) {
    require(argc>=2,"case required");
    const std::string name=argv[1];
    const int arg=argc>2?atoi(argv[2]):0;
    Max86141Runner runner; CaptureOutput out; seed(runner);
    HdrParameters p;
    uint16_t seconds=2;
    if (name=="dump" && argc>2) {
        const char *input=argv[2];
        require(HdrParameters::fromHex(input,p) && !*input && p.valid(),"invalid dump HDR payload");
    }
    if (name=="parameters") {
        char hex[21]; p.toHex(hex);
        require(std::string(hex)=="01010404040808080302","wrong HDR defaults/wire encoding");
        const char *input="0300FFFFFF0000000003";
        require(HdrParameters::fromHex(input,p) && !*input && !p.valid(),"low nominal current validation missing");
        input="0003000000FFFFFF0300";
        require(HdrParameters::fromHex(input,p) && p.valid(),"zero/max current or all range codes rejected");
        input="0101040404080808030Z";
        require(!HdrParameters::fromHex(input,p),"invalid hex accepted");
        input="010104"; require(!HdrParameters::fromHex(input,p),"short hex accepted");
        input="0101abcdefabcdef0302";
        require(HdrParameters::fromHex(input,p) && p.valid(),"lowercase hex rejected");
        p.toHex(hex); require(std::string(hex)=="0101ABCDEFABCDEF0302","hex not canonical uppercase");
        require(p.minimumFrames(1)==23 && p.maximumFrames(1)==27,"wrong 2pct plus one count limits");
        require(p.frameCountValid(2,282,282) && p.frameCountValid(2,312,312),"inclusive count limits rejected");
        require(!p.frameCountValid(2,276,276) && !p.frameCountValid(2,318,318) &&
                !p.frameCountValid(2,300,299) && !p.frameCountValid(2,301,301),"count bounds/alignment missing");
        return 0;
    }
    if (name=="invalid") {
        if (arg==0) seconds=0;
        else if (arg==1) seconds=61;
        else if (arg==2) p.data[0]=4;
        else if (arg==3) p.data[1]=4;
        else if (arg==4) p.data[8]=4;
        else if (arg==5) p.data[9]=4;
        else {p.data[2+(arg-6)%3]=9; p.data[0]=3; p.data[1]=0;}
        require(!runner.startHdrAcquisition(seconds,p,out),"invalid HDR accepted");
        require(fakeSpi.writes.empty(),"invalid HDR wrote hardware");return 0;
    }
    if (name=="config") {
        p.data[0]=arg%4; p.data[1]=(arg+1)%4;
        for (uint8_t i=0;i<3;++i) {p.data[2+i]=i*20; p.data[5+i]=255-i*20;}
        p.data[8]=arg%4; p.data[9]=(arg+1)%4;
    }
    if (name=="zero") for (uint8_t i=2;i<8;++i) p.data[i]=0;
    if (name=="probe") runner.probePassed_=false;
    if (name=="safety_start") runner.setSafetyCheck(unhealthy);
    if (name=="busy") runner.streaming_=true;
    if (name=="probe" || name=="safety_start" || name=="busy") {
        require(!runner.startHdrAcquisition(seconds,p,out),"HDR startup gate missing");
        require(out.text.find("HDR_")==std::string::npos,"gated HDR emitted metadata");return 0;
    }
    if (name=="corrupt" || name=="late_corrupt") {
        fakeSpi.corruptRegister=arg;
        if (arg==2 || arg==10) fakeSpi.corruptMask=2;
        if (name=="late_corrupt") fakeSpi.corruptAfterReads=arg==13?2:1;
        require(!runner.startHdrAcquisition(seconds,p,out),"HDR corrupt register accepted");
        stopped(runner);
        require(out.text.find("HDR_CONFIG")==std::string::npos,"HDR claimed verified on mismatch");return 0;
    }
    if (name=="metadata_capacity" || name=="metadata_short") {
        out.reject=name=="metadata_capacity"; out.shortWrite=name=="metadata_short";
        require(!runner.startHdrAcquisition(seconds,p,out),"HDR metadata output error accepted");
        stopped(runner);return 0;
    }
    if (name=="baseline") {
        fakeSpi.registers[0]=arg;
        require(!runner.startHdrAcquisition(seconds,p,out),"HDR baseline analog fault lost");
        stopped(runner);return 0;
    }
    require(runner.startHdrAcquisition(seconds,p,out),"HDR start rejected");
    require(runner.diagnosticSnapshot(fakeMillis).led==5,"HDR diagnostic mode not 5");
    require(out.text.find("elapsed_ms,")==std::string::npos,"HDR header before synchronization");
    char hex[21];p.toHex(hex);
    require(out.text.find("HDR_CONFIG protocol=1 sps=25 slots=6\n")==0,"HDR protocol metadata wrong");
    require(out.text.find(std::string("HDR_CONFIG data=")+hex+"\n")!=std::string::npos,"HDR payload metadata wrong");
    const uint8_t regs[]={2,3,9,10,13,16,17,18,19,21,32,33,34,35,36,37,38,39,40,41,42,43};
    size_t previous=out.text.find("HDR_CONFIG verified=yes\n");
    require(previous!=std::string::npos,"HDR verified marker absent");
    char line[100];
    for (uint8_t address:regs) {
        require(fakeSpi.registers[address]==p.expectedRegister(address),"wrong actual HDR register");
        require(fakeSpi.reads[address]>=2,"HDR missing independent fresh readback");
        snprintf(line,sizeof(line),"HDR_REG addr=0x%02X value=0x%02X\n",address,fakeSpi.registers[address]);
        const size_t pos=out.text.find(line);
        require(pos!=std::string::npos && pos>previous,"HDR register metadata order"); previous=pos;
    }
    require(fakeSpi.registers[0x20]==0x21 && fakeSpi.registers[0x21]==0xA3 && fakeSpi.registers[0x22]==0xCB,
            "HDR physical-driver duplicate sequence wrong");
    require(out.maxWrite<=63,"HDR metadata exceeds bounded USB writes");
    require(!runner.temperatureEnabled_,"HDR temperature enabled");
    if (name=="stop") {require(runner.stop(out),"HDR STOP failed");stopped(runner);return 0;}
    if (name=="legacy") {
        require(runner.stop(out),"HDR stop failed");out.text.clear();out.capacity=4096;
        require(runner.startWearStream(2,out),"legacy after HDR failed");
        require(!runner.hdrMode_ && !runner.fullMode_ && fakeSpi.registers[0x21]==3 &&
                fakeSpi.registers[0x22]==0 && fakeSpi.registers[0x26]==0 && fakeSpi.registers[0x2B]==0 &&
                fakeSpi.registers[0x11]==0x2B,"HDR settings leaked to legacy");return 0;
    }
    fakeMillis+=250;runner.pollStream(out);
    require(!runner.diagnosticAcquisitionStarted_,"HDR acquisition clock began before synchronization");
    if (name=="restart") {
        require(runner.stop(out),"HDR sync STOP failed");fakeMillis+=1000;
        require(runner.startHdrAcquisition(seconds,p,out),"HDR restart failed");
        fakeMillis+=10;runner.pollStream(out);
        require(runner.streamSettling_ && !runner.diagnosticAcquisitionStarted_,"HDR stale sync leaked on restart");
        fakeMillis=runner.streamStart_+250;runner.pollStream(out);
    }
    if (name=="timeout") {
        fakeMillis=runner.fullSyncStart_+p.syncTimeoutMs()-1;runner.pollStream(out);
        require(runner.streaming(),"HDR sync timed out early");
        ++fakeMillis;runner.pollStream(out);stopped(runner);
        require(!runner.lastSucceeded(),"HDR sync timeout passed");return 0;
    }
    if (name=="prefix") hdrWords(12-arg,arg);
    if (name=="sync_order") {hdrWords(1,1);hdrWords(3,1);}
    hdrWords();
    if (name=="sync_output" || name=="header_capacity") {
        out.reject=name=="sync_output";out.capacity=name=="header_capacity"?30:63;
    }
    fakeMillis+=10;runner.pollStream(out);resetFifo();
    if (name=="sync_order" || name=="sync_output" || name=="header_capacity") {
        stopped(runner);require(!runner.lastSucceeded(),"HDR sync/output failure passed");return 0;
    }
    require(runner.diagnosticAcquisitionStarted_,"HDR sync did not start clock");
    snprintf(line,sizeof(line),"HDR_SYNC discarded=%u\n",name=="prefix"?arg:0);
    const size_t sync=out.text.find(line);
    const size_t header=out.text.find("elapsed_ms,slot,phase,led,wavelength_nm,tag,ppg,value\n");
    require(sync>previous && header>sync && header!=std::string::npos,"HDR synchronization/header order wrong");
    for (uint8_t i=0;i<12;++i) {
        const uint8_t slot=i/2+1,led=(slot-1)%3+1;
        snprintf(line,sizeof(line),"%lu,%u,%s,%u,%u,0x%02X,%u,%u\n",
                 static_cast<unsigned long>(fakeMillis-runner.acquisitionStart_),slot,slot<=3?"low":"high",led,
                 Max86141Runner::wavelength(led),hdrTags[i],i%2+1,100+i);
        require(out.text.find(line,header)!=std::string::npos,"HDR slot/phase/LED/tag/PPG mapping wrong");
    }
    require(runner.streamStats_.ppg1.count==6 && runner.streamStats_.ppg2.count==6 && runner.txAcceptedRows_==12,
            "HDR did not retain all twelve rows");
    if (name=="config" || name=="prefix" || name=="restart") return 0;
    if (name=="split" || name=="split_order") {
        const size_t before=fakeSpi.writes.size();
        const uint8_t chunks[]={1,2,3,6};
        uint8_t first=0;
        for (uint8_t count:chunks) {
            hdrWords(first,count);fakeMillis+=10;runner.pollStream(out);resetFifo();
            first+=count;
        }
        require(runner.nextWearWord_==0 && runner.streamStats_.ppg1.count==12 && runner.streamStats_.ppg2.count==12,
                "HDR split SPI reads lost frame/phase ordering");
        require(before==fakeSpi.writes.size(),"HDR split read wrote current/temperature registers");
        if (name=="split_order") {
            hdrWords(0,5);fakeMillis+=10;runner.pollStream(out);resetFifo();
            hdrWords(6,1);fakeMillis+=10;runner.pollStream(out);stopped(runner);
            require(!runner.lastSucceeded(),"HDR out-of-order tag across reads accepted");
        }
        return 0;
    }
    if (name=="safety") {
        runner.setSafetyCheck(unhealthy);fakeMillis+=10;runner.pollStream(out);
        require(!runner.streaming(),"HDR safety guard missing");return 0;
    }
    if (name=="poll" || name=="final") {
        fakeSpi.registers[0]=arg;
        if (name=="final") require(!runner.finishAcquisition(runner.streamStats_,out),"HDR final alarm accepted");
        else {fakeMillis+=10;runner.pollStream(out);}
        stopped(runner);require(!runner.lastSucceeded(),"HDR alarm passed");return 0;
    }
    if (name=="output" || name=="short" || name=="order" || name=="tag" || name=="overflow") {
        hdrWords();
        if (name=="output") out.reject=true;
        if (name=="short") out.shortWrite=true;
        if (name=="order") fakeSpi.fifo[0]=uint8_t((uint32_t(2)<<19)>>16);
        if (name=="tag") fakeSpi.fifo[0]=uint8_t((uint32_t(31)<<19)>>16);
        if (name=="overflow") fakeSpi.registers[6]=1;
        fakeMillis+=10;runner.pollStream(out);stopped(runner);
        require(!runner.lastSucceeded(),"HDR data/output fault passed");return 0;
    }
    const size_t acquisitionWrites=fakeSpi.writes.size();
    const uint32_t frames=name=="too_few"?46:name=="too_many"?53:50;
    for (uint32_t i=1;i<frames;++i) {
        hdrWords();fakeMillis=runner.acquisitionStart_+i*(name=="too_many"?37:40);runner.pollStream(out);resetFifo();
    }
    require(fakeSpi.writes.size()==acquisitionWrites && fakeSpi.reads[0x40]==0,
            "HDR acquisition wrote SPI registers or accessed temperature");
    if (name=="end_pending" || name=="end_timeout") {
        hdrWords(0,7);fakeMillis=runner.acquisitionStart_+1999;runner.pollStream(out);resetFifo();
        require(runner.nextWearWord_==7,"HDR endpoint fixture did not leave partial frame");
        if (name=="end_pending") {
            hdrWords(7,5);fakeMillis=runner.acquisitionStart_+2060;runner.pollStream(out);stopped(runner);
            require(runner.lastSucceeded() && runner.streamStats_.ppg1.count==306 && runner.streamStats_.ppg2.count==306,
                    "HDR existing frame could not finish at bounded 60ms tail");
        } else {
            fakeMillis=runner.acquisitionStart_+2061;runner.pollStream(out);stopped(runner);
            require(!runner.lastSucceeded() && std::string(runner.lastStatus()).find("endpoint timeout")!=std::string::npos,
                    "HDR tail timeout missing");
        }
        return 0;
    }
    if (name=="end_new") hdrWords();
    if (name=="safety_final") {
        runner.setSafetyCheck(unhealthy);
        const unsigned reads = fakeSpi.reads[6];
        fakeMillis=runner.acquisitionStart_+2000;runner.pollStream(out);
        require(!runner.streaming() && !runner.lastSucceeded() && runner.streamStats_.acquisitionError,
                "HDR ignored power safety failure at final frame boundary");
        require(fakeSpi.reads[6] == reads, "HDR touched SPI after final safety failure");
        return 0;
    }
    if (name=="overflow_final") fakeSpi.registers[6] = 1;
    fakeMillis=runner.acquisitionStart_+2000;runner.pollStream(out);stopped(runner);
    if (name=="overflow_final") {
        require(!runner.lastSucceeded(), "HDR ignored final overflow at a complete frame boundary");
        require(runner.streamStats_.fifoOverflowCount == 1, "HDR final overflow was not retained");
        return 0;
    }
    if (name=="too_few" || name=="too_many") require(!runner.lastSucceeded(),"HDR count tolerance not enforced");
    else {
        require(runner.lastSucceeded(),out.text.c_str());
        require(out.text.find("PASS capture count1=300 count2=300 issues=0x0000\n")!=std::string::npos,
                "HDR PASS counts wrong or post-deadline frame admitted");
    }
    if (name=="dump") std::cout<<out.text;
    return 0;
}
