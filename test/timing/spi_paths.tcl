# LibreLane OpenROAD.STAPostPNR sources this file once per extraction/PVT corner.
puts "%OL_CREATE_REPORT spi-miso.rpt"
foreach {name port} {cs {uio_out[3]} sclk {uio_out[0]}} {
    puts "SPI $name fall max"
    report_checks -fall_to [get_ports $port] -path_delay max -format full_clock_expanded -digits 6
}
foreach sense {rise fall} {
    puts "SPI miso $sense max"
    report_checks -${sense}_from [get_ports {uio_in[2]}] -path_delay max -format full_clock_expanded -digits 6
}
puts "%OL_END_REPORT"
