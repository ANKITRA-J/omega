module queue_proof(input clk);
    (* anyseq *) reg [3:0] requests;
    (* anyseq *) reg [127:0] words;
    (* anyseq *) reg pop;
    wire [3:0] grants;
    wire [2:0] used;
    wire valid;
    wire [31:0] head;
    reg started=0;
    wire [1:0] first,rd,wr;
    omega_queue dut(.clk(clk),.reset(!started),.requests(requests),.words(words),
        .pop(pop),.grants(grants),.valid(valid),.head(head),.used(used),
        .first(first),.rd(rd),.wr(wr));
    wire push=|grants;
    reg [2:0] pending=0;
    (* anyconst *) reg [1:0] owner;
    wire [1:0] remaining=owner-first;
    // Eligible arbitration opportunities, not time spent behind a full queue.
    always @(posedge clk) begin
        started<=1;
        if(started) begin
            assert(used<=4);
            assert(valid==(used!=0));
            assert((grants & ~requests)==0);
            assert((grants & (grants-1'b1))==0);
            assert(push==((|requests) && used<4));
            if($past(started)) begin
                case({$past(push),$past(pop && valid)})
                  1: assert(used==$past(used)-1);
                  2: assert(used==$past(used)+1);
                  default: assert(used==$past(used));
                endcase
            end
            if(!requests[owner] || grants[owner]) pending<=0;
            else if(used<4) pending<=pending+1;
            assert(wr==(rd+used[1:0]));
            assert(pending<4);
            assert(pending+{1'b0,remaining}<=3);
            if($past(started && valid && !pop)) assert(head==$past(head));
            cover(used==4 && pop);
            cover(pending==3 && grants[owner]);
        end
    end
endmodule
